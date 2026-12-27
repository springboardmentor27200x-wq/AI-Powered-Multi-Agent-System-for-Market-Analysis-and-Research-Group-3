
from pydantic import BaseModel, ConfigDict, Field


class RiskAnalysisInput(BaseModel):
    ticker: str
    period: str = "1y"
    risk_free_rate: float = Field(default=0.0, ge=0.0)


class RiskAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    agent_name: str
    ticker: str
    period: str
    records_analyzed: int
    daily_returns_count: int
    annualized_return_percent: float
    annualized_volatility_percent: float
    maximum_drawdown_percent: float
    sharpe_ratio: float | None
    risk_free_rate: float
    risk_level: str
    observations: list[str]
    source: str
    status: str
