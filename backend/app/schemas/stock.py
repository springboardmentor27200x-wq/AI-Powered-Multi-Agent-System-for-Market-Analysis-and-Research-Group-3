from typing import Optional, List
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field


class StockBase(BaseModel):
    ticker: str = Field(..., description="Stock ticker symbol (e.g. RELIANCE, TCS)")
    name: str = Field(..., description="Full legal name of the company")
    exchange: str = Field(..., description="Stock exchange (NSE or BSE)")
    isin: Optional[str] = Field(None, description="ISIN number")
    sector: Optional[str] = Field(None, description="Broad industry sector")
    industry: Optional[str] = Field(None, description="Detailed industry")
    currency: str = Field("INR", description="Trading currency")
    provider_symbol: str = Field(..., description="Provider specific symbol (e.g. RELIANCE.NS, 500325.BO)")
    bse_code: Optional[str] = Field(None, description="BSE security scrip code")


class StockCreate(StockBase):
    pass


class StockResponse(StockBase):
    id: int
    created_at: datetime
    updated_at: datetime
    selection_warnings: Optional[List[str]] = None

    model_config = ConfigDict(from_attributes=True)


class StockSearchResult(BaseModel):
    ticker: str
    name: str
    exchange: str
    bse_code: Optional[str] = None
    isin: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    provider_symbol: str
    match_score: Optional[float] = None
    is_saved: bool = False
    id: Optional[int] = None


class StockSearchResponse(BaseModel):
    query: str
    exchange_filter: Optional[str] = None
    total_matches: int
    history_id: Optional[int] = None
    results: List[StockSearchResult]
