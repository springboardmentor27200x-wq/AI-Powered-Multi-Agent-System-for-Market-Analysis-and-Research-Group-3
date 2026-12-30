import re
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Market = Literal["NSE", "BSE", "US"]
Period = Literal["1mo", "3mo", "6mo", "1y", "2y", "5y", "max"]
Interval = Literal["1d", "1wk", "1mo"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ------------------------------------------------------------------ auth
class _EmailMixin(BaseModel):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v


class RegisterIn(_EmailMixin):
    password: str = Field(min_length=8, max_length=128)


class LoginIn(_EmailMixin):
    password: str = Field(min_length=1, max_length=128)


class Preferences(BaseModel):
    default_market: Market = "NSE"
    default_period: Period = "1y"


class UserOut(BaseModel):
    user_id: str
    email: str
    preferences: Preferences
    created_at: datetime


class AuthOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


# ------------------------------------------------------------------ market data
class SearchResult(BaseModel):
    symbol: str
    name: str
    exchange: str | None = None
    market: Market
    quote_type: str | None = None


class CompanyProfile(BaseModel):
    symbol: str
    name: str | None = None
    sector: str | None = None
    industry: str | None = None
    exchange: str | None = None
    currency: str | None = None
    country: str | None = None
    website: str | None = None
    market_cap: float | None = None
    summary: str | None = None


class PriceBar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class ValidationIssue(BaseModel):
    code: str
    severity: Literal["error", "warning", "info"]
    message: str
    count: int
    sample_dates: list[str] = []


class ValidationReport(BaseModel):
    rows_in: int
    rows_out: int
    usable: bool
    issues: list[ValidationIssue]


class SourceInfo(BaseModel):
    provider: str
    source_url: str
    retrieved_at: datetime
    content_hash: str


class HistoryResponse(BaseModel):
    ticker: str
    market: Market
    period: Period
    interval: Interval
    currency: str | None = None
    bars: list[PriceBar]
    validation: ValidationReport
    source: SourceInfo


# ------------------------------------------------------------------ tasks & watchlist
class TaskCreate(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market = "NSE"
    period: Period = "1y"


class SourceDocumentOut(BaseModel):
    source_id: str
    source_type: str
    title: str
    source_url: str | None = None
    published_at: datetime | None = None
    retrieved_at: datetime
    content_hash: str


class TaskOut(BaseModel):
    task_id: str
    ticker: str
    market: str
    requested_period: str
    status: str
    created_at: datetime
    completed_at: datetime | None = None
    sources: list[SourceDocumentOut] = []


class SavedStockIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)
    market: Market = "NSE"
    name: str | None = Field(default=None, max_length=200)


class SavedStockOut(BaseModel):
    saved_stock_id: str
    ticker: str
    market: str
    name: str | None = None
    created_at: datetime
