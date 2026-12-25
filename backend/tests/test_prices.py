import pandas as pd
import pytest

from app.providers.base import ProviderMeta
from app.services import ingestion as ingestion_module
from tests.conftest import instrument_id


def _prices(client, iid, **params):
    return client.get(f"/api/instruments/{iid}/prices", params=params)


def test_prices_require_authentication(client, seeded):
    iid = instrument_id(seeded, "RELIANCE")
    response = client.get(f"/api/instruments/{iid}/prices")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "not_authenticated"


def test_prices_from_recorded_fixture(auth_client, seeded):
    iid = instrument_id(seeded, "RELIANCE")
    response = _prices(auth_client, iid, period="1Y")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["provider_mode"] == "recorded"
    assert body["source"] == "recorded"
    assert body["price_basis"] == "raw"
    assert body["cached"] is False
    assert body["instrument"]["symbol"] == "RELIANCE"
    assert body["period"] == "1Y"

    bars = body["bars"]
    assert len(bars) > 200
    dates = [bar["date"] for bar in bars]
    assert dates == sorted(dates)
    assert all(bar["is_adjusted"] is False for bar in bars)
    assert all(bar["high"] >= bar["low"] for bar in bars)

    quality = body["quality"]
    assert quality["status"] == "ok"
    assert quality["rows_stored"] == len(bars)
    assert quality["window_start"] == dates[0]
    assert quality["window_end"] == dates[-1]
    assert quality["findings"] == []


def test_period_window_grows(auth_client, seeded):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    one_year = _prices(auth_client, iid, period="1Y", refresh="true").json()
    five_year = _prices(auth_client, iid, period="5Y", refresh="true").json()
    assert len(five_year["bars"]) > len(one_year["bars"])


def test_second_request_is_served_from_cache(auth_client, seeded, monkeypatch):
    iid = instrument_id(seeded, "TCS")
    assert _prices(auth_client, iid, period="2Y").status_code == 200

    def _explode(settings):  # pragma: no cover - only called on a cache miss
        raise AssertionError("provider must not be called when the cache is fresh")

    monkeypatch.setattr(ingestion_module, "get_price_provider", _explode)
    cached = _prices(auth_client, iid, period="2Y")
    assert cached.status_code == 200
    assert cached.json()["cached"] is True
    assert cached.json()["bars"]


def test_refresh_bypasses_cache(auth_client, seeded):
    iid = instrument_id(seeded, "TCS")
    _prices(auth_client, iid, period="1Y")
    refreshed = _prices(auth_client, iid, period="1Y", refresh="true")
    assert refreshed.status_code == 200
    assert refreshed.json()["cached"] is False


def test_invalid_period_rejected(auth_client, seeded):
    iid = instrument_id(seeded, "RELIANCE")
    assert _prices(auth_client, iid, period="3Y").status_code == 422


def test_unknown_instrument_returns_404(auth_client, seeded):
    response = _prices(auth_client, 999_999)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "instrument_not_found"


def test_contract_violation_is_rejected(auth_client, seeded, monkeypatch):
    iid = instrument_id(seeded, "RELIANCE")

    from app.providers.recorded_provider import RecordedProvider
    from tests.conftest import BACKEND_ROOT

    class StubProvider:
        name = "stub"

        def __init__(self) -> None:
            self.inner = RecordedProvider(BACKEND_ROOT / "app" / "data" / "fixtures")

        def fetch_daily(self, ref, period):
            frame, meta = self.inner.fetch_daily(ref, period)
            return frame, ProviderMeta(
                currency="USD",  # RELIANCE is INR -> hard failure
                timezone=meta.timezone,
                as_of=meta.as_of,
            )

    monkeypatch.setattr(ingestion_module, "get_price_provider", lambda settings: StubProvider())
    response = _prices(auth_client, iid, period="1Y")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "provider_contract_violation"

    from sqlalchemy import select

    from app.models import DataQualityReport

    report = seeded.scalar(
        select(DataQualityReport).order_by(DataQualityReport.id.desc()).limit(1)
    )
    assert report is not None
    assert report.status == "failed"


def test_no_usable_data(auth_client, seeded, monkeypatch):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")

    class EmptyProvider:
        name = "empty"

        def fetch_daily(self, ref, period):
            return pd.DataFrame(), ProviderMeta(currency="USD", timezone=ref.timezone)

    monkeypatch.setattr(ingestion_module, "get_price_provider", lambda settings: EmptyProvider())
    response = _prices(auth_client, iid, period="1Y")
    assert response.status_code == 502
    assert response.json()["error"]["code"] == "no_usable_data"


def test_provider_unavailable(auth_client, seeded, monkeypatch):
    from app.providers.base import ProviderUnavailableError

    iid = instrument_id(seeded, "MSFT", "NASDAQ")

    class DownProvider:
        name = "down"

        def fetch_daily(self, ref, period):
            raise ProviderUnavailableError("boom")

    monkeypatch.setattr(ingestion_module, "get_price_provider", lambda settings: DownProvider())
    response = _prices(auth_client, iid, period="1Y")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "provider_unavailable"


@pytest.mark.parametrize("symbol,exchange", [("RELIANCE", "NSE"), ("AAPL", "NASDAQ")])
def test_both_markets_ingest(auth_client, seeded, symbol, exchange):
    iid = instrument_id(seeded, symbol, exchange)
    response = _prices(auth_client, iid, period="1Y")
    assert response.status_code == 200
    assert response.json()["instrument"]["market"] in {"US", "IN"}
