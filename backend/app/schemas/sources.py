from typing import Optional, List, Dict, Any
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class DataSourceResponse(BaseModel):
    id: int
    name: str
    category: str = Field(..., description="MARKET_DATA, DOCUMENTS, NEWS, FINANCIAL_STATEMENTS, METADATA")
    status: str = Field(..., description="AVAILABLE, DEGRADED, PARTIAL, STALE, IN_PROGRESS, RESTRICTED, UNAVAILABLE, FAILED")
    last_successful_retrieval: Optional[datetime] = None
    last_failed_retrieval: Optional[datetime] = None
    record_count: int = 0
    global_stored_count: Optional[int] = None
    latest_ingestion_records: Optional[int] = None
    last_stock_id: Optional[int] = None
    last_stock_record_count: Optional[int] = None
    per_stock_counts: List[Dict[str, Any]] = Field(default_factory=list)
    error_message: Optional[str] = None
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DataSourcesListResponse(BaseModel):
    total_sources: int
    sources: List[DataSourceResponse]
