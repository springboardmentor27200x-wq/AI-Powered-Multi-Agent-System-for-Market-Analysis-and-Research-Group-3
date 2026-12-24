
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class StockSearchResult(BaseModel):
    symbol: str
    company_name: str
    exchange: str | None = None
    quote_type: str | None = None


class HistoricalPrice(BaseModel):
    date: datetime
    open: float
    high: float
    low: float
    close: float
    volume: int | None = None


class HistoricalDataResponse(BaseModel):
    symbol: str
    interval: str
    start_date: str
    end_date: str
    count: int
    data: list[HistoricalPrice]
