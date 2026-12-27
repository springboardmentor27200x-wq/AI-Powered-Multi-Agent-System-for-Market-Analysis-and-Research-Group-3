
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict


class FundamentalAnalysisInput(BaseModel):
    ticker: str


class FundamentalAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    agent_name: str
    ticker: str
    company: Optional[str] = None
    currency: Optional[str] = None
    financial_data: dict[str, Any]
    ratios: dict[str, Optional[float]]
    observations: list[str]
    data_quality: Optional[Any] = None
    source: str
    limitations: list[str] = []
    status: str

