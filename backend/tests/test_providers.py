import pandas as pd
import pytest

from app.models import Period
from app.providers.base import (
    PRICE_COLUMNS,
    InstrumentRef,
    ProviderUnavailableError,
    UnknownSymbolError,
)
from app.providers.recorded_provider import RecordedProvider
from app.providers.registry import get_price_provider
from app.providers.yfinance_provider import YFinanceProvider
from tests.conftest import BACKEND_ROOT

FIXTURES = BACKEND_ROOT / "app" / "data" / "fixtures"

IN_REF = InstrumentRef(
    id=1,
    symbol="RELIANCE",
    exchange="NSE",
    market="IN",
    provider_symbol="RELIANCE.NS",
    currency="INR",
    timezone="Asia/Kolkata",
)


def _yf_frame(days: int = 5) -> pd.DataFrame:
    index = pd.DatetimeIndex(
        [pd.Timestamp(f"2025-06-{day:02d} 15:30", tz="Asia/Kolkata") for day in range(2, 2 + days)]
    ).rename("Date")
    return pd.DataFrame(
        {
            "Open": [100.0] * days,
            "High": [101.0] * days,
            "Low": [99.0] * days,
            "Close": [100.5] * days,
            "Adj Close": [99.5] * days,
            "Volume": [1234] * days,
        },
        index=index,
    )


class FakeTicker:
    def __init__(self, symbol: str) -> None:
        self.symbol = symbol

    def history(self, **kwargs) -> pd.DataFrame:
        return _yf_frame()

    @property
    def fast_info(self) -> dict:
        return {
            "currency": "INR",
            "exchange": "NSE",
            "timezone": "Asia/Kolkata",
            "yearHigh": 110.0,
            "yearLow": 90.0,
        }


def test_yfinance_columns_and_local_dates(monkeypatch):
    monkeypatch.setattr("yfinance.Ticker", FakeTicker)
    frame, meta = YFinanceProvider().fetch_daily(IN_REF, Period.Y1)

    assert list(frame.columns) == PRICE_COLUMNS
    assert frame["date"].iloc[0].isoformat() == "2025-06-02"
    assert meta.currency == "INR"
    assert meta.timezone == "Asia/Kolkata"
    assert meta.fifty_two_week_high == 110.0
    assert meta.as_of.isoformat() == "2025-06-06"


def test_yfinance_empty_frame_is_unknown_symbol(monkeypatch):
    class EmptyTicker(FakeTicker):
        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr("yfinance.Ticker", EmptyTicker)
    with pytest.raises(UnknownSymbolError):
        YFinanceProvider().fetch_daily(IN_REF, Period.Y1)


def test_yfinance_transport_error_is_unavailable(monkeypatch):
    class BrokenTicker(FakeTicker):
        def history(self, **kwargs) -> pd.DataFrame:
            raise RuntimeError("connection reset")

    monkeypatch.setattr("yfinance.Ticker", BrokenTicker)
    with pytest.raises(ProviderUnavailableError):
        YFinanceProvider().fetch_daily(IN_REF, Period.Y1)


def test_yfinance_metadata_failure_keeps_prices(monkeypatch):
    class NoMetaTicker(FakeTicker):
        @property
        def fast_info(self) -> dict:
            raise RuntimeError("no metadata")

    monkeypatch.setattr("yfinance.Ticker", NoMetaTicker)
    frame, meta = YFinanceProvider().fetch_daily(IN_REF, Period.Y1)
    assert len(frame) == 5
    assert meta.currency is None


def test_recorded_provider_slices_by_period():
    provider = RecordedProvider(FIXTURES)
    short, short_meta = provider.fetch_daily(IN_REF, Period.Y1)
    long, _ = provider.fetch_daily(IN_REF, Period.Y5)
    assert len(short) < len(long)
    assert short_meta.currency == "INR"
    assert list(short.columns) == PRICE_COLUMNS
    assert short["date"].is_monotonic_increasing


def test_recorded_provider_missing_fixture():
    provider = RecordedProvider(FIXTURES / "does-not-exist")
    with pytest.raises(ProviderUnavailableError):
        provider.fetch_daily(IN_REF, Period.Y1)


def test_recorded_provider_supports_bse_suffix(tmp_path):
    provider = RecordedProvider(tmp_path)
    bse_ref = InstrumentRef(
        id=2,
        symbol="TCS",
        exchange="BSE",
        market="IN",
        provider_symbol="TCS.BO",
        currency="INR",
        timezone="Asia/Kolkata",
    )
    frame = pd.DataFrame(
        {
            "date": ["2025-06-02", "2025-06-03"],
            "open": [1.0, 1.0],
            "high": [2.0, 2.0],
            "low": [0.5, 0.5],
            "close": [1.5, 1.5],
            "adj_close": [1.5, 1.5],
            "volume": [10, 10],
        }
    )
    frame.to_csv(tmp_path / "TCS.BO.csv", index=False)

    bars, meta = provider.fetch_daily(bse_ref, Period.Y1)
    assert len(bars) == 2
    assert meta.currency is None  # no _meta.json entry


def test_live_is_the_only_runtime_provider(app_settings):
    from pydantic import ValidationError

    from app.config import Settings

    assert isinstance(get_price_provider(Settings(_env_file=None, provider_mode="live")),
                      YFinanceProvider)
    with pytest.raises(ValidationError, match="Only live"):
        Settings(_env_file=None, environment="development", provider_mode="recorded")
    assert isinstance(get_price_provider(app_settings), RecordedProvider)


def test_chart_metadata_reuses_history_and_normalizes_india_timezone(monkeypatch):
    class Ticker(FakeTicker):
        history_metadata = {
            "currency": "INR",
            "exchangeTimezoneName": "Asia/Calcutta",
            "timezone": "IST",
            "fiftyTwoWeekHigh": 115.0,
        }

    monkeypatch.setattr("yfinance.Ticker", Ticker)
    _, meta = YFinanceProvider().fetch_daily(IN_REF, Period.Y1)
    assert meta.fifty_two_week_high == 115.0
    assert meta.timezone == "Asia/Kolkata"


def test_chart_throttling_triggers_provider_pause(monkeypatch):
    from yfinance.exceptions import YFRateLimitError

    from app.providers.snapshot_cache import ProviderThrottled

    class ThrottledTicker(FakeTicker):
        def history(self, **kwargs):
            raise YFRateLimitError()

    monkeypatch.setattr("yfinance.Ticker", ThrottledTicker)
    with pytest.raises(ProviderThrottled):
        YFinanceProvider().fetch_daily(IN_REF, Period.Y1)
