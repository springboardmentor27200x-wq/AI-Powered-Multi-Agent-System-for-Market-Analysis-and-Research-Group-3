import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field


class OHLCVRecord(BaseModel):
    id: Optional[int] = None
    date: datetime.date = Field(..., description="Trading date")
    open: float = Field(..., description="Opening price")
    high: float = Field(..., description="Highest price of the day")
    low: float = Field(..., description="Lowest price of the day")
    close: float = Field(..., description="Closing price")
    adj_close: Optional[float] = Field(None, description="Adjusted closing price")
    volume: int = Field(..., description="Trading volume")
    source: str = Field("yfinance", description="Market data provider")
    retrieved_at: Optional[datetime.datetime] = None
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    sma_20_adj: Optional[float] = None
    sma_50_adj: Optional[float] = None
    sma_200_adj: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class MarketDataSummary(BaseModel):
    latest_price: Optional[float] = None
    previous_close: Optional[float] = None
    change: Optional[float] = None
    change_percent: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    latest_volume: Optional[int] = None
    market_cap: Optional[float] = None
    currency: str = "INR"
    latest_trading_date: Optional[datetime.date] = None
    retrieved_at: Optional[datetime.datetime] = None
    data_points_count: int = 0
    total_stored_sessions: int = 0
    source: str = "yfinance"


class MarketDataResponse(BaseModel):
    stock_id: int
    ticker: str
    exchange: str
    provider_symbol: str
    period: str
    requested_period: Optional[str] = None
    effective_start_date: Optional[datetime.date] = None
    effective_end_date: Optional[datetime.date] = None
    available_start_date: Optional[datetime.date] = None
    available_end_date: Optional[datetime.date] = None
    total_stored_sessions: int = 0
    incomplete_coverage: bool = False
    coverage_note: Optional[str] = None
    freshness_status: str = "CURRENT_EOD"
    freshness_note: Optional[str] = None
    provider_warning: Optional[str] = None
    source_mode: str = "STORED_PROVIDER"
    is_synthetic_demo: bool = False
    source_disclosure: Optional[str] = None
    summary: MarketDataSummary
    prices: List[OHLCVRecord]
    retrieved_at: Optional[datetime.datetime] = None
    is_stale: bool = False
