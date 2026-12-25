import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


class FinancialDocumentResponse(BaseModel):
    id: int
    stock_id: int
    title: str
    document_type: str = Field(..., description="Annual Report, Quarterly Result, Investor Presentation, Corporate Announcement")
    publication_date: Optional[datetime.date] = None
    fiscal_year: Optional[str] = None
    fiscal_quarter: Optional[str] = None
    reporting_period: Optional[str] = None
    source_url: str
    source_name: str
    file_format: str = "PDF"
    file_size_bytes: Optional[int] = None
    page_count: Optional[int] = None
    extraction_status: str = Field("PENDING", description="SUCCESS, PARTIAL, RESTRICTED, UNAVAILABLE, FAILED")
    extracted_summary: Optional[str] = None
    is_substantive_extraction: bool = False
    content_quality_note: Optional[str] = None
    raw_metadata: Optional[Dict[str, Any]] = None
    retrieved_at: datetime.datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    stock_id: int
    ticker: str
    exchange: str
    total_count: int
    category_counts: Dict[str, int]
    documents: List[FinancialDocumentResponse]
    retrieved_at: Optional[datetime.datetime] = None
    source_statuses: Dict[str, str]
