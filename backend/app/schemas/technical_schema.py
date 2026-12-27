
from typing import Optional, Any

from pydantic import BaseModel, ConfigDict


class TechnicalAnalysisInput(BaseModel):
    ticker: str
    period: str = "1y"


class TechnicalAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    agent_name: str
    ticker: str
    latest_close: float
    indicators: dict[str, Optional[float]]
    observations: list[str]
    records_analyzed: int
    source: str
    status: str
