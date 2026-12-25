from typing import Optional, List, Dict
from datetime import datetime
from pydantic import BaseModel, Field


class RefreshRequest(BaseModel):
    refresh_market_data: bool = True
    refresh_news: bool = True
    refresh_documents: bool = False  # Refreshed less frequently as per requirements
    historical_period: str = Field("1y", description="Configurable period e.g. 1mo, 3mo, 6mo, 1y, 2y, 5y")


class RefreshResponse(BaseModel):
    job_id: int
    stock_id: int
    ticker: str
    exchange: str
    status: str
    records_ingested: int
    records_skipped: int
    details: Dict[str, str]
    completed_at: Optional[datetime] = None


class JobStatusResponse(BaseModel):
    id: int
    job_type: str
    stock_id: Optional[int] = None
    status: str
    records_ingested: int
    records_skipped: int
    error_details: Optional[str] = None
    started_at: datetime
    completed_at: Optional[datetime] = None
