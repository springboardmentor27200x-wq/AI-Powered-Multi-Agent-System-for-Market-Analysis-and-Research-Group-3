"""Instrument, price and data-quality response models."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.models import Exchange, Market, Period


class InstrumentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    name: str
    exchange: Exchange
    market: Market
    currency: str
    display: str


class InstrumentDetail(InstrumentSummary):
    timezone: str
    sector: str | None
    provider_symbol: str
    is_active: bool


class InstrumentSearchResponse(BaseModel):
    items: list[InstrumentSummary]
    total: int
    provider_unavailable: bool = False


class SectorPeersResponse(BaseModel):
    instrument_id: int
    sector: str | None
    peers: list[InstrumentDetail]


class PriceBarOut(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float | None
    volume: int
    is_adjusted: bool


class QualityFindingOut(BaseModel):
    code: str
    severity: str
    count: int
    message: str
    dates: list[str] = []


class QualityReportOut(BaseModel):
    id: int
    status: str
    provider: str
    period: Period
    rows_fetched: int
    rows_stored: int
    rows_dropped: int
    rows_quarantined: int
    duplicates_removed: int
    window_start: date | None
    window_end: date | None
    findings: list[QualityFindingOut]
    created_at: datetime


class PriceSeriesOut(BaseModel):
    instrument: InstrumentSummary
    period: Period
    price_basis: str
    source: str
    source_url: str | None = None
    captured_at: datetime | None = None
    provider_mode: str
    cached: bool
    bars: list[PriceBarOut]
    quality: QualityReportOut
