import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pandas as pd
import pytest

from app import cli
from app.providers import fundamentals
from app.providers.base import InstrumentRef, ProviderUnavailableError
from app.services.fundamentals import annual_ratios


@pytest.mark.parametrize("symbol", ["AAPL", "RELIANCE"])
def test_demo_ratios(seeded, capsys, symbol):
    assert cli.main(["fundamentals", symbol, "--as-of", "2025-12-01"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "success"
    assert "Synthetic" in result["sources"][0]["title"]
    assert result["ratios"] == pytest.approx(
        {
            "net_margin": 0.1,
            "debt_to_equity": 0.5,
            "revenue_growth": 0.2,
            "price_to_annual_earnings": 75,
            "price_to_book": 15,
            "roe": 0.24,
        }
    )


def test_fixture_cutoff(seeded, capsys):
    assert cli.main(["fundamentals", "AAPL", "--as-of", "2025-01-01"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "unavailable"


def test_missing_and_negative_inputs():
    ratios, limitations = annual_ratios({"income": -8, "revenue": 40, "equity": 0}, {}, 10)
    assert ratios == {"net_margin": -0.2}
    assert len(limitations) == 5


def test_operating_revenue_growth_compares_the_same_statement_line():
    income = pd.DataFrame(
        [[120, None], [110, 100]], index=["TotalRevenue", "OperatingRevenue"],
        columns=pd.to_datetime(["2025-03-31", "2024-03-31"]),
    )
    years = fundamentals.yahoo_years(income, pd.DataFrame())
    ratios, limitations = annual_ratios(years[date(2025, 3, 31)], years[date(2024, 3, 31)], None)

    assert ratios == {"operating_revenue_growth": pytest.approx(0.1)}
    assert "Total revenue was unavailable for one or both fiscal years." in limitations


def test_sec_filters_quarters_future_filings_and_units():
    annual = dict(form="10-K", filed="2025-02-01", start="2024-01-01", end="2024-12-31", val=100)
    rows = [
        annual,
        annual | {"start": "2024-10-01", "val": 20},
        annual | {"filed": "2026-01-01", "val": 200},
    ]
    payload = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": rows, "EUR": []}}}}}
    assert fundamentals.sec_years(payload, date(2025, 12, 1)) == {
        date(2024, 12, 31): {"revenue": 100}
    }


@pytest.mark.parametrize(
    ("symbol", "exchange", "market", "provider_symbol", "currency", "timezone", "quoted_currency"),
    [
        ("RELIANCE", "NSE", "IN", "RELIANCE.NS", "INR", "Asia/Kolkata", "USD"),
        ("AAPL", "NASDAQ", "US", "AAPL", "USD", "America/New_York", "USD"),
    ],
)
def test_yahoo_statements_use_raw_fields_and_match_currency(
    monkeypatch, symbol, exchange, market, provider_symbol, currency, timezone, quoted_currency
):
    stamp = pd.Timestamp("2025-03-31")
    ticker = SimpleNamespace(
        get_info=lambda: {
            "financialCurrency": currency, "currency": quoted_currency, "marketCap": 90,
        },
        get_income_stmt=lambda pretty: pd.DataFrame(
            {stamp: [100]}, index=["Total Revenue" if pretty else "TotalRevenue"]
        ),
        get_balance_sheet=lambda pretty: pd.DataFrame(
            {stamp: [20]}, index=["Total Debt" if pretty else "TotalDebt"]
        ),
    )
    monkeypatch.setattr(fundamentals.yf, "Ticker", lambda symbol: ticker)
    ref = InstrumentRef(1, symbol, exchange, market, provider_symbol, currency, timezone)
    settings = SimpleNamespace(provider_mode="live", sec_user_agent="")
    years, cap, sources = fundamentals.load_statements(ref, datetime.now(UTC).date(), settings)
    assert years[stamp.date()] == {"revenue": 100, "debt": 20}
    assert cap == (90 if quoted_currency == currency else None)
    assert sources[0].title == "Yahoo Finance annual statements"
    with pytest.raises(ProviderUnavailableError):
        fundamentals.load_statements(ref, date(2025, 3, 31), settings)


def test_peer_comparison_requires_comparable_years_and_cites_each_company(seeded, monkeypatch,
                                                                         app_settings):
    from app.models import Instrument
    from app.schemas.agents import AnalysisInput, Source
    from app.services import fundamentals as service
    from app.services.ingestion import instrument_ref
    from tests.conftest import instrument_id

    peer_end = date(2025, 3, 31)

    def statements(ref, cutoff, settings):
        end = peer_end if ref.symbol == "INFY" else date(2025, 3, 31)
        values = {"income": 20 if ref.symbol == "INFY" else 10, "revenue": 100,
                  "debt": 20, "equity": 50}
        source = Source(title=ref.symbol, url=f"https://example.org/{ref.symbol}",
                        retrieved_at="2025-07-01T00:00:00Z")
        prior = {"income": 8, "revenue": 80, "equity": 50}
        return {end: values, date(2024, 3, 31): prior}, 100, [source]

    monkeypatch.setattr(service, "load_statements", statements)
    stock = seeded.get(Instrument, instrument_id(seeded, "TCS"))
    request = AnalysisInput(instrument=instrument_ref(stock), as_of=date(2025, 8, 1))
    result = service.analyze(request, app_settings, seeded)
    assert result.peer_symbol == "INFY" and result.peer_margin == pytest.approx(0.2)
    assert {source.title for source in result.sources} == {"TCS", "INFY"}
    assert any("8 INR" in text and "10" in text for text in result.findings)
    peer_end = date(2024, 9, 30)
    result = service.analyze(request, app_settings, seeded)
    assert result.peer_margin is None and result.status == "partial"


def test_reporting_currency_keeps_margins_and_blocks_mixed_valuations(monkeypatch, seeded,
                                                                      app_settings):
    from app.models import Instrument
    from app.schemas.agents import AnalysisInput
    from app.services import fundamentals as service
    from app.services.ingestion import instrument_ref
    from tests.conftest import instrument_id

    dates = [pd.Timestamp("2025-03-31"), pd.Timestamp("2024-03-31")]
    ticker = SimpleNamespace(
        get_info=lambda: {"financialCurrency": "USD", "currency": "INR", "marketCap": 8000},
        get_income_stmt=lambda pretty: pd.DataFrame(
            [[100, 80], [12, 9]], columns=dates, index=["TotalRevenue", "NetIncome"]),
        get_balance_sheet=lambda pretty: pd.DataFrame(
            [[40, 30], [10, 8]], columns=dates, index=["StockholdersEquity", "TotalDebt"]),
    )
    monkeypatch.setattr(fundamentals.yf, "Ticker", lambda symbol: ticker)
    stock = seeded.get(Instrument, instrument_id(seeded, "INFY"))
    result = service.analyze(
        AnalysisInput(instrument=instrument_ref(stock), as_of=datetime.now(UTC).date()),
        app_settings.model_copy(update={"provider_mode": "live"}),
    )
    assert result.ratios["net_margin"] == 0.12 and result.sources[0].currency == "USD"
    assert "price_to_book" not in result.ratios and "price_to_annual_earnings" not in result.ratios
    assert any("9 USD" in text for text in result.findings)


def test_sector_benchmark_empty_when_no_comparable_peers_in_recorded_mode(seeded, app_settings):
    from app.models import Instrument
    from app.schemas.agents import AnalysisInput
    from app.services import fundamentals as service
    from app.services.ingestion import instrument_ref
    from tests.conftest import instrument_id

    stock = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    result = service.analyze(
        AnalysisInput(instrument=instrument_ref(stock), as_of=date(2025, 12, 1)),
        app_settings,
        seeded,
    )
    assert result.status == "success"
    assert result.limitations == []
    assert result.sector_benchmark is not None
    assert result.sector_benchmark.sector == "Information Technology"
    assert result.sector_benchmark.peer_count == 0
    assert result.sector_benchmark.peers == []
    assert result.sector_benchmark.sources == []


def test_sector_benchmark_computes_medians_and_scopes_sources(seeded, monkeypatch, app_settings):
    from app.models import Instrument
    from app.schemas.agents import AnalysisInput, Source
    from app.services import fundamentals as service
    from app.services.ingestion import instrument_ref
    from tests.conftest import instrument_id

    def statements(ref, cutoff, settings):
        margins = {"AAPL": 0.10, "MSFT": 0.30, "NVDA": 0.40, "AMD": 0.20, "TCS": 0.15}
        if ref.symbol not in margins:
            raise ValueError("unavailable")
        margin = margins[ref.symbol]
        current = {
            "revenue": 100.0,
            "income": 100.0 * margin,
            "debt": 20.0,
            "equity": 50.0,
        }
        prior = {"revenue": 80.0, "income": 80.0 * margin, "equity": 50.0}
        source = Source(
            title=f"{ref.symbol} statement",
            url=f"https://example.org/{ref.symbol}",
            retrieved_at="2025-07-01T00:00:00Z",
        )
        return {date(2025, 3, 31): current, date(2024, 3, 31): prior}, 200.0, [source]

    monkeypatch.setattr(service, "load_statements", statements)
    stock = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    result = service.analyze(
        AnalysisInput(instrument=instrument_ref(stock), as_of=date(2025, 8, 1)),
        app_settings,
        seeded,
    )
    benchmark = result.sector_benchmark
    assert benchmark is not None
    assert benchmark.sector == "Information Technology"
    assert benchmark.peer_count == 4
    # Same-market US peers (AMD, MSFT, NVDA) appear before IN peer (TCS).
    assert [p.symbol for p in benchmark.peers] == ["AMD", "MSFT", "NVDA", "TCS"]
    # Margins: 0.15, 0.20, 0.30, 0.40 -> median is 0.25.
    assert benchmark.median_net_margin == pytest.approx(0.25)
    assert benchmark.median_revenue_growth == pytest.approx(0.25)
    assert {s.title for s in benchmark.sources} == {
        "AMD statement",
        "MSFT statement",
        "NVDA statement",
        "TCS statement",
    }
    # Target is not in PEERS, so result.peer_symbol falls back to first comparable same-market peer
    # and result.sources contains only target + that fallback peer (not all sector peers).
    assert result.peer_symbol == "AMD"
    assert result.peer_margin == pytest.approx(0.20)
    assert {s.title for s in result.sources} == {"AAPL statement", "AMD statement"}
