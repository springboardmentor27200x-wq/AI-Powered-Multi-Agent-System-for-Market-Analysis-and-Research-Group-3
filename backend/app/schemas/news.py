from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class FinancialNewsResponse(BaseModel):
    id: int
    stock_id: int
    headline: str
    publisher: str
    url: str
    canonical_url: Optional[str] = None
    content_hash: str
    published_at: Optional[datetime] = None
    retrieved_at: datetime
    source_type: str = Field(..., description="RSS_FEED, FINANCIAL_PORTAL, EXCHANGE_ANNOUNCEMENT")
    source_name: str
    source_category: Optional[str] = Field(
        None,
        description="Publisher editorial category: FINANCIAL_JOURNALISM, CORPORATE_ANNOUNCEMENT, REGULATORY_DISCLOSURE, MARKET_COMMENTARY, SOCIAL_MEDIA",
    )
    excerpt: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class NewsListResponse(BaseModel):
    stock_id: int
    ticker: str
    exchange: str
    total_count: int
    news: List[FinancialNewsResponse]
    retrieved_at: Optional[datetime] = None
    sources_used: List[str]
