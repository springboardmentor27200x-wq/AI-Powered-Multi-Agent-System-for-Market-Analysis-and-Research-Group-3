"""Provider contracts shared by every market-data source.

Only the price provider is implemented in Milestone 1; the fundamentals and news
protocols are the Milestone 2 extension points.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

import pandas as pd

from app.models import Period

# yfinance period string and the equivalent day count used to slice fixtures.
YF_PERIOD: dict[str, tuple[str, int]] = {
    Period.Y1.value: ("1y", 365),
    Period.Y2.value: ("2y", 730),
    Period.Y5.value: ("5y", 1826),
}

EXPECTED_CURRENCY: dict[str, str] = {"US": "USD", "IN": "INR"}
EXPECTED_TIMEZONE: dict[str, str] = {"US": "America/New_York", "IN": "Asia/Kolkata"}

PRICE_COLUMNS = ["date", "open", "high", "low", "close", "adj_close", "volume"]


@dataclass(frozen=True)
class InstrumentRef:
    """Everything a provider needs to know about a listing."""

    id: int
    symbol: str
    exchange: str
    market: str
    provider_symbol: str
    currency: str
    timezone: str


@dataclass(frozen=True)
class ProviderMeta:
    """Provider-reported metadata used for contract checks and cross-checks."""

    currency: str | None = None
    exchange: str | None = None
    timezone: str | None = None
    fifty_two_week_high: float | None = None
    fifty_two_week_low: float | None = None
    as_of: date | None = None
    source: str | None = None
    source_url: str | None = None
    captured_at: datetime | None = None


class ProviderError(Exception):
    """Base class for provider failures."""


class UnknownSymbolError(ProviderError):
    """The provider has no data for the requested symbol."""


class ProviderUnavailableError(ProviderError):
    """The provider could not be reached or returned an unusable payload."""


class MissingPriceFixture(ProviderUnavailableError):
    """No local price snapshot exists for this listing."""


class ProviderContractError(ProviderError):
    """Provider metadata contradicts the instrument registry."""


class PriceProvider(Protocol):
    name: str

    def fetch_daily(self, ref: InstrumentRef, period: Period) -> tuple[pd.DataFrame, ProviderMeta]:
        """Return daily bars (PRICE_COLUMNS) and provider metadata."""


class FundamentalsProvider(Protocol):
    """Milestone 2 slot: company profile and statements."""

    def fetch_profile(self, ref: InstrumentRef) -> dict: ...


class NewsProvider(Protocol):
    """Milestone 2 slot: recent news items."""

    def fetch_news(self, ref: InstrumentRef, since: date) -> list[dict]: ...


def empty_price_frame() -> pd.DataFrame:
    return pd.DataFrame({column: pd.Series(dtype="object") for column in PRICE_COLUMNS})
