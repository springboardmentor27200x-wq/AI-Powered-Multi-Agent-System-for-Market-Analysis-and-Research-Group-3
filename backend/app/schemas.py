from typing import Literal, Optional

from pydantic import BaseModel, Field, HttpUrl, field_validator


class SymbolInput(BaseModel):
    symbol: str = Field(pattern=r"^[A-Za-z0-9.^=-]{1,15}$")


class StockSearchResult(BaseModel):
    symbol: str
    name: str
    exchange: Optional[str] = None
    quote_type: Optional[str] = None


class StockSearchResponse(BaseModel):
    query: str
    results: list[StockSearchResult]


class SavedStock(BaseModel):
    symbol: str
    created_at: str


class RatioSet(BaseModel):
    trailing_pe: Optional[float] = None
    forward_pe: Optional[float] = None
    price_to_book: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    return_on_equity: Optional[float] = None
    profit_margin: Optional[float] = None
    revenue_growth: Optional[float] = None
    earnings_growth: Optional[float] = None
    free_cash_flow: Optional[float] = None


class SourceInformation(BaseModel):
    source: str
    source_type: str
    url: Optional[HttpUrl] = None
    published_at: Optional[str] = None


class AgentBase(BaseModel):
    agent: str
    symbol: str
    generated_at: str
    summary: str
    status: Literal["completed", "partial", "unavailable", "failed"] = "completed"
    insights: list[str] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list)
    sources: list[SourceInformation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error_message: Optional[str] = None


class FinancialPeriod(BaseModel):
    period_ended: str
    revenue: Optional[float] = None
    net_income: Optional[float] = None
    operating_income: Optional[float] = None


class FundamentalOutput(AgentBase):
    company_name: str
    currency: str
    exchange: str = ""
    sector: Optional[str] = None
    industry: Optional[str] = None
    website: Optional[str] = None
    description: Optional[str] = None
    price: float
    market_cap: Optional[float] = None
    ratios: RatioSet
    financial_history: list[FinancialPeriod] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    conclusion: str = ""
    profitability_analysis: str
    financial_stability_analysis: str


class TechnicalPoint(BaseModel):
    date: str
    open: Optional[float] = None
    high: Optional[float] = None
    low: Optional[float] = None
    close: float
    volume: Optional[float] = None
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    ema_12: Optional[float] = None
    ema_26: Optional[float] = None
    rsi_14: Optional[float] = None
    historical_volatility: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None


class TechnicalOutput(AgentBase):
    currency: str
    trend: str
    conclusion: str = ""
    historical_volatility: Optional[float] = None
    conditions: list[str] = Field(default_factory=list)
    indicators: list[TechnicalPoint]


class NewsItem(BaseModel):
    title: str
    url: str
    source: str
    published_at: str
    summary: Optional[str] = None
    sentiment: str
    event_type: str = "General"


class NewsOutput(AgentBase):
    sentiment: str
    sentiment_score: float
    source: str
    articles: list[NewsItem]
    conflicting_reports: bool = False
    uncertainties: list[str] = Field(default_factory=list)


class RiskMetrics(BaseModel):
    annualized_volatility: Optional[float] = None
    max_drawdown: Optional[float] = None
    daily_var_95: Optional[float] = None
    sharpe_ratio: Optional[float] = None
    beta: Optional[float] = None


class RiskOutput(AgentBase):
    risk_level: str
    metrics: RiskMetrics
    sector_risks: list[str] = Field(default_factory=list)
    conflicting_findings: list[str] = Field(default_factory=list)


class ResearchReport(BaseModel):
    task_id: int
    symbol: str
    generated_at: str
    overall_assessment: str
    executive_summary: str
    fundamental: FundamentalOutput
    technical: TechnicalOutput
    news: NewsOutput
    risk: RiskOutput
    conflicting_findings: list[str] = Field(default_factory=list)
    sources: list[SourceInformation] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    anomalies: Optional["AnomalyAnalysis"] = None
    relationships: Optional["RelationshipAnalysis"] = None
    evidence: list["EvidenceRecord"] = Field(default_factory=list)
    evidence_verification: Optional["EvidenceVerificationOutput"] = None
    signal_accountability: Optional["SignalAccountability"] = None


class AnomalyEvent(BaseModel):
    symbol: str
    event_date: str
    anomaly_type: Literal["price_movement", "volume", "volatility"]
    severity: Literal["low", "moderate", "high"]
    observed_value: float
    expected_value: float
    z_score: float
    explanation: str
    related_news: list[SourceInformation] = Field(default_factory=list)


class AnomalyAnalysis(BaseModel):
    agent: str = "market_anomaly"
    symbol: str
    generated_at: str
    status: Literal["completed", "partial", "unavailable"]
    events: list[AnomalyEvent] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ScenarioInput(BaseModel):
    name: str = Field(default="Untitled scenario", min_length=1, max_length=100)
    revenue_change: float = Field(default=0, ge=-1, le=5)
    interest_rate_change: float = Field(default=0, ge=-0.2, le=0.2)
    operating_cost_change: float = Field(default=0, ge=-1, le=5)
    market_drawdown: float = Field(default=0, ge=0, le=1)
    debt_change: float = Field(default=0, ge=-1, le=5)

    @field_validator(
        "revenue_change",
        "interest_rate_change",
        "operating_cost_change",
        "market_drawdown",
        "debt_change",
        mode="before",
    )
    @classmethod
    def require_numeric_scenario_inputs(cls, value):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("Scenario values must be numeric")
        return value


class ScenarioMetric(BaseModel):
    name: str
    baseline: Optional[float] = None
    scenario: Optional[float] = None
    unit: str
    status: Literal["calculated", "unavailable"]


class ScenarioOutput(BaseModel):
    scenario_id: Optional[int] = None
    agent: str = "scenario_simulation"
    status: Literal["completed", "partial", "unavailable"] = "completed"
    symbol: str
    name: str
    hypothetical: Literal[True] = True
    generated_at: str
    assumptions: list[str]
    limitations: list[str]
    inputs: ScenarioInput
    metrics: list[ScenarioMetric]


class RelationshipEdge(BaseModel):
    source_symbol: str
    target: str
    relationship_type: Literal[
        "same_industry", "same_sector", "shared_news"
    ]
    confidence: float = Field(ge=0, le=1)
    evidence: list[SourceInformation] = Field(default_factory=list)
    explanation: str


class RelationshipAnalysis(BaseModel):
    agent: str = "hidden_connections"
    symbol: str
    generated_at: str
    status: Literal["completed", "partial", "unavailable"]
    edges: list[RelationshipEdge] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidenceRecord(BaseModel):
    subject_type: Literal["fact", "calculation", "interpretation", "hypothesis"]
    subject: str
    statement: str
    source: Optional[SourceInformation] = None
    retrieved_at: str
    supporting_evidence: list[str] = Field(default_factory=list)
    contradictory_evidence: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0, le=1)
    freshness: Literal["current", "stale", "unknown"]
    verification_status: Literal[
        "source_linked", "calculated", "interpretation", "unverified"
    ]


class EvidenceVerificationOutput(BaseModel):
    agent: str = "evidence_verification"
    symbol: str
    generated_at: str
    status: Literal["completed", "partial", "unavailable"]
    records: list[EvidenceRecord] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SignalAccountability(BaseModel):
    agent: str = "prediction_accountability"
    symbol: str
    generated_at: str
    status: Literal["completed", "partial", "unavailable"] = "completed"
    signal: Literal["Bullish", "Bearish", "Neutral", "Insufficient data"]
    signal_date: str
    baseline_price: float
    horizon_sessions: int = 20
    evaluation_status: Literal["pending", "evaluated", "not_directional"]
    actual_date: Optional[str] = None
    actual_return: Optional[float] = None
    direction_correct: Optional[bool] = None
    market_condition: Literal["bullish", "bearish", "neutral", "unavailable"] = "unavailable"
    risk_level: Optional[str] = None


class PredictionHistoryItem(BaseModel):
    prediction_id: int
    symbol: str
    signal: str
    signal_date: str
    baseline_price: float
    horizon_sessions: int
    created_at: str
    actual_date: Optional[str] = None
    actual_price: Optional[float] = None
    actual_return: Optional[float] = None
    direction_correct: Optional[bool] = None
    evaluated_at: Optional[str] = None
    evaluation_status: Literal[
        "pending", "evaluated", "not_directional", "unavailable"
    ] = "pending"
    market_condition: Literal["bullish", "bearish", "neutral", "unavailable"] = "unavailable"
    risk_level: Optional[str] = None


class TimelineEvent(BaseModel):
    event_date: str
    event_type: Literal["price", "financial_result", "news", "anomaly", "risk"]
    title: str
    summary: str
    evidence: list[str] = Field(default_factory=list)


class ResearchPreferences(BaseModel):
    investment_horizon: Literal["short", "medium", "long"] = "medium"
    risk_tolerance: Literal["low", "moderate", "high"] = "moderate"
    preferred_sectors: list[str] = Field(default_factory=list, max_length=20)
    saved_stocks: list[str] = Field(default_factory=list, max_length=100)
    research_preferences: dict[str, bool] = Field(default_factory=dict)


ResearchReport.model_rebuild()


class ResearchHistoryItem(BaseModel):
    task_id: int
    symbol: str
    market: str
    status: str
    summary: str
    generated_at: str
