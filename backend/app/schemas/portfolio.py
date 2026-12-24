from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class SavedStockCreate(BaseModel):
    symbol: str = Field(min_length=1, max_length=24)
    company_name: str | None = Field(default=None, max_length=200)


class SavedStockOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    company_name: str | None = None
    exchange: str | None = None
    created_at: datetime


class StockHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    company_name: str | None = None
    exchange: str | None = None
    view_count: int
    last_viewed_at: datetime
