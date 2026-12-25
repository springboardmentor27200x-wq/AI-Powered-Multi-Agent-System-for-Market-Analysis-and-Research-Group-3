"""Shared input and discriminated result contracts for standalone research agents."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, HttpUrl, model_validator

from app.models import Period
from app.providers.base import InstrumentRef


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class AnalysisInput(Contract):
    instrument: InstrumentRef
    period: Period = Period.Y2
    as_of: date


class Source(Contract):
    publisher: str | None = None
    currency: str | None = None
    title: str
    url: HttpUrl
    retrieved_at: AwareDatetime
    published_at: AwareDatetime | None = None
    updated_at: AwareDatetime | None = None


class Result(Contract):
    request: AnalysisInput
    status: Literal["success", "partial", "unavailable"]
    findings: list[str]
    sources: list[Source]
    limitations: list[str]

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if self.status != "success" and not self.limitations:
            raise ValueError("Partial and unavailable results require a limitation")
        if self.status != "unavailable" and not self.sources:
            raise ValueError("Available findings require source metadata")
        return self


class PeerComparisonRow(Contract):
    symbol: str
    name: str
    exchange: str
    market: str
    fiscal_year_end: date
    net_margin: float | None = None
    revenue_growth: float | None = None
    roe: float | None = None
    debt_to_equity: float | None = None
    price_to_annual_earnings: float | None = None
    price_to_book: float | None = None


class SectorBenchmark(Contract):
    sector: str
    peer_count: int = Field(ge=0)
    median_net_margin: float | None = None
    median_revenue_growth: float | None = None
    median_roe: float | None = None
    median_debt_to_equity: float | None = None
    median_pe: float | None = None
    median_pb: float | None = None
    peers: list[PeerComparisonRow] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)


class FundamentalResult(Result):
    agent: Literal["fundamental"]
    ratios: dict[str, float]
    fiscal_year_end: date | None = None
    peer_symbol: str | None = None
    peer_margin: float | None = None
    sector_benchmark: SectorBenchmark | None = None


class IndicatorPoint(Contract):
    date: date
    sma: float | None
    ema: float | None
    rsi: Annotated[float, Field(ge=0, le=100)] | None
    macd: float | None
    macd_signal: float | None = None
    macd_histogram: float | None = None


class TechnicalResult(Result):
    agent: Literal["technical"]
    price_basis: Literal["adjusted_close"] = "adjusted_close"
    indicators: list[IndicatorPoint]
    annualized_volatility: Annotated[float, Field(ge=0)] | None = None


class NewsItem(Contract):
    summary: str
    sentiment: Literal["positive", "negative", "neutral"]
    event_type: Literal["earnings", "guidance", "acquisition", "regulatory", "other"] = "other"
    context: str | None = None
    official: bool = False
    source: Source = Field(description="Publication supporting this summary")

    @model_validator(mode="after")
    def require_publication_date(self) -> Self:
        if self.source.published_at is None and self.source.updated_at is None:
            raise ValueError("News items require a publication or source update date")
        return self


class NewsResult(Result):
    agent: Literal["news"]
    articles: list[NewsItem]


class RiskFinding(Contract):
    text: str
    section: Literal["risk", "conflicts"]
    sources: list[Source]


class RiskResult(Result):
    attributed_findings: list[RiskFinding] = Field(default_factory=list)
    agent: Literal["risk"]
    annualized_volatility: Annotated[float, Field(ge=0)] | None
    maximum_drawdown: Annotated[float, Field(ge=-1, le=0)] | None


AgentResult = Annotated[
    FundamentalResult | TechnicalResult | NewsResult | RiskResult, Field(discriminator="agent")
]


class TechnicalSummary(Result):
    latest: IndicatorPoint | None
    annualized_volatility: float | None = None


class ResearchBrief(Contract):
    generated_at: AwareDatetime
    mode: Literal["live", "recorded"]
    price_source: str | None = None
    fundamentals: FundamentalResult
    technical: TechnicalSummary
    news: NewsResult
    risk: RiskResult
