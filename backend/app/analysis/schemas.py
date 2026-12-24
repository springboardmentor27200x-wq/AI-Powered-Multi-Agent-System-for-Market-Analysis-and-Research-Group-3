from typing import Literal

from pydantic import BaseModel, Field

AgentStatus = Literal["completed", "partial", "unavailable", "failed"]


class FundamentalRatios(BaseModel):
    pe: float | None = None
    pb: float | None = None
    roe: float | None = None


class FundamentalData(BaseModel):
    ratios: FundamentalRatios = Field(default_factory=FundamentalRatios)
    calculation_sources: dict[str, str] = Field(default_factory=dict)
    source_fields: dict[str, str] = Field(default_factory=dict)
    method: str = ""
    limitations: list[str] = Field(default_factory=list)


class IndicatorPoint(BaseModel):
    date: str
    value: float


class TechnicalLatest(BaseModel):
    sma_20: float | None = None
    ema_20: float | None = None
    rsi_14: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_histogram: float | None = None


class TechnicalData(BaseModel):
    latest: TechnicalLatest
    series: dict[str, list[IndicatorPoint]]
    minimum_observations: dict[str, int]
    method: str


class NewsArticle(BaseModel):
    id: str
    title: str
    snippet: str = ""
    source: str
    url: str
    published_at: str | None = None
    sentiment: float | None = None


class NewsData(BaseModel):
    symbol: str
    articles: list[NewsArticle] = Field(default_factory=list)
    article_count: int = 0
    mean_entity_sentiment: float | None = None
    sentiment_observations: int = 0
    window_days: int = 7


class RiskData(BaseModel):
    observations: int = 0
    annualized_volatility: float | None = None
    historical_var_95_daily: float | None = None
    max_drawdown: float | None = None
    method: str


class FundamentalAgentOutput(BaseModel):
    agent_name: Literal["fundamental"] = "fundamental"
    status: AgentStatus
    data: FundamentalData
    limitations: list[str] = Field(default_factory=list)


class TechnicalAgentOutput(BaseModel):
    agent_name: Literal["technical"] = "technical"
    status: AgentStatus
    data: TechnicalData
    limitations: list[str] = Field(default_factory=list)


class NewsAgentOutput(BaseModel):
    agent_name: Literal["news"] = "news"
    status: AgentStatus
    data: NewsData
    limitations: list[str] = Field(default_factory=list)


class RiskAgentOutput(BaseModel):
    agent_name: Literal["risk"] = "risk"
    status: AgentStatus
    data: RiskData
    limitations: list[str] = Field(default_factory=list)


class StockAnalysis(BaseModel):
    symbol: str
    data_symbol: str
    fundamental: FundamentalAgentOutput
    technical: TechnicalAgentOutput
    news: NewsAgentOutput
    risk: RiskAgentOutput
