"""Live market data via yfinance (unofficial Yahoo Finance client)."""

import logging
from datetime import UTC, datetime

import pandas as pd
from yfinance.exceptions import YFRateLimitError

from app.models import Period
from app.providers.base import (
    PRICE_COLUMNS,
    YF_PERIOD,
    InstrumentRef,
    ProviderMeta,
    ProviderUnavailableError,
    UnknownSymbolError,
)
from app.providers.snapshot_cache import ProviderThrottled

logger = logging.getLogger(__name__)

_YF_COLUMNS = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Adj Close": "adj_close",
    "Volume": "volume",
}


class YFinanceProvider:
    name = "yfinance"

    def fetch_daily(self, ref: InstrumentRef, period: Period) -> tuple[pd.DataFrame, ProviderMeta]:
        import yfinance as yf

        yf_period, _ = YF_PERIOD[period.value]
        try:
            ticker = yf.Ticker(ref.provider_symbol)
            raw = ticker.history(
                period=yf_period, interval="1d", auto_adjust=False, actions=False, timeout=8
            )
        except YFRateLimitError:
            raise ProviderThrottled("Daily prices temporarily rate limited.") from None
        except Exception as exc:  # noqa: BLE001 - any transport failure is "unavailable"
            raise ProviderUnavailableError(
                f"yfinance request failed for {ref.provider_symbol}: {exc}"
            ) from exc

        if raw is None or raw.empty:
            raise UnknownSymbolError(
                f"yfinance returned no rows for {ref.provider_symbol}"
            )

        frame = raw.reset_index()
        # Exchange-local dates: Yahoo returns a tz-aware index.
        dates = pd.to_datetime(frame["Date"], utc=True).dt.tz_convert(ref.timezone).dt.date
        out = pd.DataFrame({"date": dates})
        for source, target in _YF_COLUMNS.items():
            out[target] = frame[source].to_numpy() if source in frame else None

        return out[PRICE_COLUMNS], self._metadata(ticker, out)

    @staticmethod
    def _metadata(ticker: object, frame: pd.DataFrame) -> ProviderMeta:
        currency = exchange = timezone = None
        year_high = year_low = None
        try:
            # Reuse the chart response. FastInfo may trigger extra quote requests.
            fast_info = getattr(ticker, "history_metadata", None)
            if not fast_info:
                fast_info = ticker.fast_info  # type: ignore[attr-defined]
            currency = fast_info.get("currency")
            exchange = fast_info.get("exchangeName") or fast_info.get("exchange")
            timezone = fast_info.get("exchangeTimezoneName") or fast_info.get("timezone")
            if timezone == "Asia/Calcutta":
                timezone = "Asia/Kolkata"
            year_high = fast_info.get("fiftyTwoWeekHigh") or fast_info.get("yearHigh")
            year_low = fast_info.get("fiftyTwoWeekLow") or fast_info.get("yearLow")
        except Exception:  # noqa: BLE001 - metadata is best effort; contract check skips None
            logger.debug("fast_info unavailable", exc_info=True)

        return ProviderMeta(
            source=YFinanceProvider.name,
            captured_at=datetime.now(UTC),
            currency=currency,
            exchange=exchange,
            timezone=timezone,
            fifty_two_week_high=float(year_high) if year_high else None,
            fifty_two_week_low=float(year_low) if year_low else None,
            as_of=max(frame["date"]) if len(frame) else None,
        )
