import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field


class SearchHistoryCreate(BaseModel):
    session_id: str = Field(..., description="Browser session UUID")
    search_action_id: Optional[str] = Field(None, max_length=64, description="Client idempotency identifier per search action")
    search_query: str = Field(..., min_length=1, max_length=256)
    exchange: Optional[str] = Field(None, description="NSE, BSE, or ALL")
    result_count: int = Field(0, ge=0)
    status: str = Field("FOUND", description="FOUND, NOT_FOUND, SELECTED, FAILED")
    stock_id: Optional[int] = Field(None, description="Optional stock ID if resolved")


class SearchHistorySelectionUpdate(BaseModel):
    stock_id: int = Field(..., description="Selected stock ID")
    session_id: Optional[str] = Field(None, description="Optional browser session UUID")
    search_action_id: Optional[str] = Field(None, max_length=64, description="Optional search action ID")


class SearchHistoryResponse(BaseModel):
    id: int
    session_id: str
    search_query: str
    stock_id: Optional[int] = None
    stock_ticker: Optional[str] = None
    stock_name: Optional[str] = None
    exchange: Optional[str] = None
    result_count: int
    status: str
    searched_at: datetime.datetime
    selected_at: Optional[datetime.datetime] = None

    model_config = ConfigDict(from_attributes=True)


class SearchHistoryListResponse(BaseModel):
    session_id: str
    total_count: int
    limit: int
    offset: int
    items: List[SearchHistoryResponse]
