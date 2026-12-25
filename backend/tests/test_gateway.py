"""Licensed market data is served only through the configured adapter."""

import io
import json
from datetime import date
from http.client import IncompleteRead
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from urllib.request import OpenerDirector

import pytest
from pydantic import ValidationError

from app.config import Settings
from app.models import Period
from app.providers import gateway
from app.providers.base import (
    PRICE_COLUMNS,
    InstrumentRef,
    ProviderContractError,
    ProviderUnavailableError,
    UnknownSymbolError,
)
from app.providers.registry import get_price_provider
from app.providers.snapshot_cache import ProviderThrottled

BASE = "https://gateway.example.org/v1/"
TOKEN = "example-placeholder"
REF = InstrumentRef(1, "M&M", "NSE", "IN", "M&M.NS", "INR", "Asia/Kolkata")
BAR = {
    "date": "2025-09-01",
    "open": 2,
    "high": 4,
    "low": 1,
    "close": 3,
    "adj_close": 2.5,
    "volume": 500,
    "is_adjusted": False,
}
PAYLOAD = {
    "exchange": "NSE",
    "symbol": "M&M.NS",
    "currency": "INR",
    "timezone": "Asia/Kolkata",
    "source_url": "https://example.org/stock",
    "captured_at": "2025-08-31T22:00:00Z",
    "bars": [BAR],
}


@pytest.fixture
def licensed():
    return Settings(
        _env_file=None, provider_mode="live", market_data_url=BASE, market_data_token=TOKEN
    )


@pytest.mark.parametrize(
    "url, token",
    [
        ("http://gateway.example.org", TOKEN),
        (BASE + "?key=private", TOKEN),
        ("https://user:secret@gateway.example.org", TOKEN),
        ("", TOKEN),
        (BASE, ""),
    ],
)
def test_gateway_config_requires_https_and_separate_credentials(url, token):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, market_data_url=url, market_data_token=token)


class Response(io.BytesIO):
    status = 200


def test_request_encodes_symbol_and_keeps_token_in_server_header(monkeypatch, licensed):
    def serve(opener, request, timeout):
        assert timeout == 8
        assert any(isinstance(h, gateway.NoRedirects) for h in opener.handlers)
        assert request.get_header("Authorization") == f"Bearer {TOKEN}"
        assert "Authorization" not in request.headers
        assert request.full_url.startswith(BASE + "prices?")
        assert TOKEN not in request.full_url
        assert parse_qs(urlsplit(request.full_url).query) == {
            "symbol": ["M&M.NS"],
            "exchange": ["NSE"],
            "period": ["1Y"],
        }
        return Response(json.dumps(PAYLOAD).encode())

    monkeypatch.setattr(OpenerDirector, "open", serve)
    prices, meta = get_price_provider(licensed).fetch_daily(REF, Period.Y1)
    assert list(prices.columns) == PRICE_COLUMNS
    assert prices.iloc[0]["adj_close"] == 2.5
    assert meta.as_of == date(2025, 9, 1)
    assert meta.source == "gateway" and meta.source_url == PAYLOAD["source_url"]
    assert TOKEN not in str(meta)


@pytest.mark.parametrize("status", [302, 401, 403, 429, 503])
def test_http_errors_close_response_and_hide_private_details(monkeypatch, licensed, status):
    response = Response(TOKEN.encode())

    def fail(*args, **kwargs):
        raise HTTPError(BASE, status, TOKEN, None, response)

    monkeypatch.setattr(OpenerDirector, "open", fail)
    expected = ProviderThrottled if status == 429 else ProviderUnavailableError
    with pytest.raises(expected) as caught:
        get_price_provider(licensed).fetch_daily(REF, Period.Y1)
    assert TOKEN not in str(caught.value)
    assert response.closed


@pytest.mark.parametrize("error", [TimeoutError(TOKEN), IncompleteRead(TOKEN.encode())])
def test_transport_outage_never_uses_public_or_recorded_provider(monkeypatch, licensed, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(OpenerDirector, "open", fail)
    monkeypatch.setattr("yfinance.Ticker", lambda *_: pytest.fail("Unexpected public access"))
    with pytest.raises(ProviderUnavailableError, match="service unavailable") as caught:
        get_price_provider(licensed).fetch_daily(REF, Period.Y1)
    assert TOKEN not in str(caught.value)


@pytest.mark.parametrize("body", [b"[]", b"bad-json", b'{"a":1} '])
def test_only_bounded_json_objects_are_accepted(monkeypatch, licensed, body):
    monkeypatch.setattr(gateway, "MAX_RESPONSE_BYTES", 7)
    monkeypatch.setattr(OpenerDirector, "open", lambda *a, **k: Response(body))
    with pytest.raises(ProviderUnavailableError):
        gateway.fetch(licensed, "news")


@pytest.mark.parametrize(
    "change",
    [
        {"exchange": "BSE"},
        {"symbol": "M&M.BO"},
        {"captured_at": "2025-09-02T10:00:00"},
        {"captured_at": "2999-09-02T10:00:00Z"},
        {"source_url": f"https://user:{TOKEN}@example.org/stock"},
        {"source_url": f"https://example.org/stock?key={TOKEN}"},
        {"source_url": f"https://example.org/{TOKEN}"},
        {"source_url": "http://example.org/stock"},
        {"bars": [{**BAR, "date": "2025-09-02"}]},
        {"bars": [{**BAR, "date": "2024-08-31"}]},
        {"bars": [{**BAR, "date": "1756684800"}]},
        {"bars": [{**BAR, "close": float("inf")}]},
        {"bars": [{**BAR, "is_adjusted": True}]},
        {"bars": [{**BAR, "is_adjusted": 0}]},
        {"bars": [{**BAR, "open": True}]},
        {"bars": [{**BAR, "adj_close": 0}]},
        {"bars": [{**BAR, "volume": 2**63}]},
    ],
)
def test_bad_prices_and_private_links_are_rejected(monkeypatch, licensed, change):
    monkeypatch.setattr(gateway, "fetch", lambda *a, **k: {**PAYLOAD, **change})
    with pytest.raises(ProviderUnavailableError) as caught:
        get_price_provider(licensed).fetch_daily(REF, Period.Y1)
    assert TOKEN not in str(caught.value)


@pytest.mark.parametrize("change", [{"currency": ""}, {"timezone": "America/New_York"}])
def test_gateway_metadata_must_match_catalog(monkeypatch, licensed, change):
    monkeypatch.setattr(gateway, "fetch", lambda *a, **k: {**PAYLOAD, **change})
    with pytest.raises(ProviderContractError):
        get_price_provider(licensed).fetch_daily(REF, Period.Y1)


def test_empty_window_reports_unavailable_symbol(monkeypatch, licensed):
    monkeypatch.setattr(gateway, "fetch", lambda *a, **k: {**PAYLOAD, "bars": []})
    with pytest.raises(UnknownSymbolError):
        get_price_provider(licensed).fetch_daily(REF, Period.Y1)


def test_gateway_rejects_reflected_token_in_public_metadata(licensed, monkeypatch):
    def serve(*args, **kwargs):
        return Response(json.dumps({"items": [{"name": f"Company {TOKEN}"}]}).encode())

    monkeypatch.setattr(OpenerDirector, "open", serve)
    with pytest.raises(ProviderUnavailableError) as caught:
        gateway.fetch(licensed, "listings", cursor="", limit=2000)
    assert TOKEN not in str(caught.value)
