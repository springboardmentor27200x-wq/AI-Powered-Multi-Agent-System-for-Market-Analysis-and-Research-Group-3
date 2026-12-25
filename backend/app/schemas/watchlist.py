import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class WatchlistAddRequest(BaseModel):
    stock_id: Optional[int] = Field(None, ge=1, description="Existing stock ID")
    ticker: Optional[str] = Field(None, min_length=1, max_length=32, description="Validated NSE/BSE stock ticker")
    exchange: Optional[str] = Field("NSE", max_length=16, description="Exchange: NSE or BSE")
    bse_code: Optional[str] = Field(None, max_length=32, description="Optional BSE code")


class WatchlistItemResponse(BaseModel):
    id: int
    user_id: int
    stock_id: int
    ticker: str
    company_name: str
    exchange: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    currency: str = "INR"
    latest_price: Optional[float] = None
    previous_close: Optional[float] = None
    change: Optional[float] = None
    change_percent: Optional[float] = None
    latest_trading_date: Optional[datetime.date] = None
    data_points_count: int = 0
    freshness_status: str = "NO_DATA"
    freshness_note: str = "No stored market price data available."
    is_stale: bool = True
    created_at: datetime.datetime


class WatchlistListResponse(BaseModel):
    total_items: int
    items: List[WatchlistItemResponse]


class WatchlistAddResponse(BaseModel):
    item: WatchlistItemResponse
    already_existed: bool = False


class WatchlistDeleteResponse(BaseModel):
    status: str = "REMOVED"
    stock_id: int
    removed: bool
