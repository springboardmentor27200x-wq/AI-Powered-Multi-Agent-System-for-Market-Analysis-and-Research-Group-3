"""Provider integration checks with all network access disabled."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event
from urllib.error import HTTPError

import pytest

from app.models import Instrument, Period, ResearchTask, User
from app.providers import fundamentals as statements
from app.providers import gateway, snapshot_cache
from app.providers import news as headlines
from app.providers.base import ProviderUnavailableError
from app.providers.snapshot_cache import ProviderThrottled, SnapshotCache
from app.schemas.agents import AnalysisInput
from app.services import fundamentals, news, reporting
from app.services.ingestion import instrument_ref
from tests.conftest import instrument_id

AS_OF = date(2025, 10, 31)
SOURCE = {
    "title": "Annual results",
    "url": "https://example.org/statement",
    "retrieved_at": "2025-10-31T12:00:00Z",
    "currency": "USD",
}
STATEMENTS = {
    "sector": "Information Technology",
    "statements": [
        {"fiscal_year_end": "2025-09-30", "revenue": 100, "income": 10, "equity": 40, "debt": 5},
        {"fiscal_year_end": "2024-09-30", "revenue": 80, "income": 12, "equity": 30},
    ],
    "source": SOURCE,
    "market_cap": 80,
    "market_cap_source": {
        **SOURCE,
        "title": "Market capitalization",
        "url": "https://example.org/market-cap",
    },
}
ARTICLE = {
    "source": {
        "title": "Earnings beat estimates",
        "url": "https://example.org/earnings",
        "publisher": "Example News",
        "published_at": "2025-10-30T12:00:00Z",
        "retrieved_at": "2025-10-31T00:00:00Z",
    },
    "excerpt": "The company reported stronger earnings.",
}


@pytest.fixture
def apple(seeded):
    return seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))


@pytest.fixture
def licensed(app_settings, monkeypatch):
    def unexpected(*args):
        pytest.fail("Licensed mode accessed a public provider")

    monkeypatch.setattr(statements.yf, "Ticker", unexpected)
    monkeypatch.setattr(statements, "sec_json", unexpected)
    monkeypatch.setattr(news, "fetch_feed", unexpected)
    monkeypatch.setattr(news, "fetch_apple_announcements", unexpected)
    monkeypatch.setattr(statements, "_STATEMENTS", SnapshotCache(ttl=100, size=8, concurrency=3))
    monkeypatch.setattr(headlines, "_LICENSED", SnapshotCache(ttl=100, size=8, concurrency=3))
    return app_settings.model_copy(
        update={"provider_mode": "live", "market_data_url": "https://feed.example.org"}
    )


def test_gateway_fetches_once_and_preserves_source_time(licensed, apple, monkeypatch):
    calls = []

    def fetch(settings, path, **params):
        calls.append((path, params))
        data = STATEMENTS if path == "fundamentals" else {"items": [ARTICLE]}
        return {**data, "symbol": "AAPL", "exchange": "NASDAQ"}

    monkeypatch.setattr(gateway, "fetch", fetch)
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF)
    first = fundamentals.analyze(request, licensed)
    assert first.ratios["price_to_book"] == 2
    assert first.sources[1].title == "Current market capitalization" and len(first.sources) == 2
    first.sources.clear()
    assert len(fundamentals.analyze(request, licensed).sources) == 2
    for _ in range(2):
        result = news.analyze(apple, licensed, AS_OF, Period.Y2)
        assert result.articles[0].summary == ARTICLE["excerpt"]
        assert result.articles[0].sentiment == "positive"
        assert result.sources[0].retrieved_at.date() == AS_OF
    common = {"symbol": "AAPL", "exchange": "NASDAQ", "as_of": AS_OF.isoformat()}
    assert calls == [("fundamentals", common), ("news", {**common, "period": "2Y"})]


@pytest.mark.parametrize(
    "change",
    [
        {"statements": [{"fiscal_year_end": "2025-09-30", "revenue": 100, "income": True}]},
        {"statements": [STATEMENTS["statements"][0]] * 2},
        {"market_cap_source": None},
        {"source": {**SOURCE, "published_at": "2025-11-30T12:00:00Z"}},
    ],
)
def test_gateway_validates_financial_inputs(licensed, apple, monkeypatch, change):
    payload = {"symbol": "AAPL", "exchange": "NASDAQ", **STATEMENTS, **change}
    monkeypatch.setattr(gateway, "fetch", lambda *args, **kwargs: payload)
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF)
    result = fundamentals.analyze(request, licensed)
    assert result.status == "unavailable" and result.ratios == {}


def test_valuation_cites_statement_and_capitalization(licensed, apple, seeded, monkeypatch):
    monkeypatch.setattr(
        gateway,
        "fetch",
        lambda *args, **kwargs: {**STATEMENTS, "symbol": "AAPL", "exchange": "NASDAQ"},
    )
    owner = User(email="valuation@example.org", password_hash="unused")
    seeded.add(owner)
    seeded.flush()
    task = ResearchTask(
        user_id=owner.id,
        instrument_id=apple.id,
        ticker=apple.symbol,
        market=apple.market,
        requested_period=Period.Y1,
        provider_mode="live",
    )
    seeded.add(task)
    seeded.commit()
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF, period=Period.Y1)
    report = reporting.build_report(
        seeded,
        task,
        apple,
        {"fundamental": fundamentals.analyze(request, licensed)},
        licensed.model_copy(update={"gemini_api_key": None}),
    )
    valuations = [row for row in report.evidence.values() if row.text.startswith("price_to_")]
    assert len(valuations) == 2
    for row in valuations:
        assert [str(report.sources[i].url) for i in row.source_ids] == [
            SOURCE["url"],
            STATEMENTS["market_cap_source"]["url"],
        ]


def test_catalog_queries_release_connections_before_live_requests(
    licensed, apple, seeded, monkeypatch
):
    def fetch(settings, path, symbol, exchange, as_of):
        assert not seeded.in_transaction()
        return {**STATEMENTS, "symbol": symbol, "exchange": exchange}

    monkeypatch.setattr(gateway, "fetch", fetch)
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF)
    result = fundamentals.analyze(request, licensed, seeded)
    assert result.status == "success"
    assert result.sector_benchmark.peer_count == 2


def test_sector_fallback_limits_live_comparisons(licensed, apple, seeded, monkeypatch):
    symbols = []

    def fetch(settings, path, symbol, exchange, as_of):
        symbols.append(symbol)
        return {**STATEMENTS, "symbol": symbol, "exchange": exchange}

    monkeypatch.setattr(gateway, "fetch", fetch)
    apple.sector = None
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF)
    result = fundamentals.analyze(request, licensed, seeded)
    assert result.sector_benchmark.sector == STATEMENTS["sector"]
    assert result.sector_benchmark.peer_count == 2
    assert len(set(symbols)) == len(symbols) == 3
    assert apple.sector is None


@pytest.mark.parametrize("failure", ["listing", "credential", "unavailable"])
def test_gateway_failure_is_sanitized_and_never_uses_public_sources(
    licensed, apple, monkeypatch, failure
):
    def fetch(settings, path, **params):
        if failure == "unavailable":
            raise ProviderUnavailableError("private-token")
        if failure == "credential":
            url = "https://private-token@example.org/"
            if path == "fundamentals":
                data = {**STATEMENTS, "source": {**SOURCE, "url": url}}
            else:
                data = {"items": [{"source": {**ARTICLE["source"], "url": url}}]}
            return {**data, "symbol": "AAPL", "exchange": "NASDAQ"}
        data = STATEMENTS if path == "fundamentals" else {"items": [ARTICLE]}
        return {**data, "symbol": "MSFT", "exchange": "NASDAQ"}

    monkeypatch.setattr(gateway, "fetch", fetch)
    request = AnalysisInput(instrument=instrument_ref(apple), as_of=AS_OF)
    for result in (fundamentals.analyze(request, licensed), news.analyze(apple, licensed, AS_OF)):
        assert result.status == "unavailable"
        assert not result.sources and "private-token" not in result.model_dump_json()


def test_provider_guards_fixture_files_outside_tests(apple, app_settings):
    settings = app_settings.model_copy(update={"environment": "development"})
    with pytest.raises(ProviderUnavailableError):
        statements.load_statements(instrument_ref(apple), date(2026, 11, 10), settings)
    with pytest.raises(ProviderUnavailableError):
        headlines.fetch_feed(apple, settings)


def test_cache_joins_same_key_and_limits_distinct_loads():
    cache = SnapshotCache(ttl=30, size=3, concurrency=1)
    started, ready = Event(), Event()
    calls = []

    def load():
        calls.append(1)
        started.set()
        assert ready.wait(timeout=3)
        return {"data": [123]}

    with ThreadPoolExecutor(max_workers=4) as pool:
        readers = [pool.submit(cache.get, "A", load) for _ in range(4)]
        try:
            assert started.wait(timeout=3)
            with pytest.raises(ProviderThrottled):
                cache.get("B", load)
        finally:
            ready.set()
        values = [reader.result() for reader in readers]
    assert len(calls) == 1
    values[0]["data"].clear()
    assert all(v["data"] == [123] for v in values[1:])
    assert cache.get("A", load)["data"] == [123]


@pytest.mark.parametrize(
    "error",
    [
        HTTPError("https://example.org", 429, "Busy", None, None),
        ProviderThrottled("Busy"),
    ],
)
def test_cache_expires_evicts_retries_and_pauses_on_429(monkeypatch, error):
    now = 0
    monkeypatch.setattr(snapshot_cache, "monotonic", lambda: now)
    cache = SnapshotCache(ttl=30, size=1, concurrency=2)
    assert cache.get("A", lambda: 1) == cache.get("A", lambda: 2) == 1
    now = 31
    assert cache.get("A", lambda: 3) == 3
    assert cache.get("B", lambda: 4) == 4
    assert cache.get("A", lambda: 5) == 5

    def fail():
        raise TimeoutError()

    def rate_limit():
        raise error

    with pytest.raises(TimeoutError):
        cache.get("B", fail)
    with pytest.raises(ProviderThrottled):
        cache.get("B", rate_limit)
    with pytest.raises(ProviderThrottled):
        cache.get("C", lambda: 6)
    assert cache.get("A", lambda: 6) == 5
    now += 61
    assert cache.get("B", lambda: 7) == 7
