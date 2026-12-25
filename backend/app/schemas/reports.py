"""API contracts for persisted research."""

from datetime import date, datetime
from typing import Literal

from pydantic import Field, field_validator

from app.models import Period, TaskStatus
from app.schemas.agents import Contract, SectorBenchmark, Source
from app.schemas.instruments import InstrumentDetail


class ResearchRequest(Contract):
    instrument_id: int = Field(gt=0)
    period: Period = Period.Y2
    question: str | None = Field(default=None, max_length=300)

    @field_validator("question")
    @classmethod
    def strip_question(cls, question: str | None) -> str | None:
        return (question or "").strip() or None


class TaskAccepted(Contract):
    task_id: int


class AgentProgress(Contract):
    agent: str
    status: TaskStatus
    quality: Literal["success", "partial", "unavailable"] | None
    attempts: int
    error: str | None


class ModelUsage(Contract):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    estimated_cost_usd: float | None = Field(default=None, ge=0)


class TaskProgress(TaskAccepted):
    elapsed_ms: int | None = None
    model_usage: ModelUsage | None = None
    status: TaskStatus
    agents: list[AgentProgress]
    error: str | None
    report_id: int | None
    skipped_sections: list[str] = Field(default_factory=list)
    scope_note: str | None = None


class FundamentalSnapshot(Contract):
    ratios: dict[str, float] = Field(default_factory=dict)
    fiscal_year_end: date | None = None
    currency: str | None = None
    peer_symbol: str | None = None
    peer_margin: float | None = None
    sector_benchmark: SectorBenchmark | None = None


class TechnicalSnapshot(Contract):
    as_of: date | None = None
    sma: float | None = None
    ema: float | None = None
    rsi: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_histogram: float | None = None
    annualized_volatility: float | None = None
    latest_close: float | None = None
    trend: str | None = None


class RiskSnapshot(Contract):
    annualized_volatility: float | None = None
    maximum_drawdown: float | None = None
    currency: str | None = None


class NewsSnapshot(Contract):
    total: int = 0
    positive: int = 0
    negative: int = 0
    neutral: int = 0


class ReportMetrics(Contract):
    fundamentals: FundamentalSnapshot | None = None
    technical: TechnicalSnapshot | None = None
    risk: RiskSnapshot | None = None
    news: NewsSnapshot | None = None


class Evidence(Contract):
    section: Literal["overview", "fundamental", "technical", "news", "risk", "conflicts"]
    kind: Literal["fact", "calculated_metric"]
    text: str
    source_ids: list[int] = Field(min_length=1)


class Interpretation(Contract):
    text: str = Field(min_length=1, max_length=700)
    evidence_ids: list[int] = Field(min_length=1)


class Narration(Contract):
    interpretations: list[Interpretation] = Field(min_length=1, max_length=8)


class ReportContent(Narration):
    overview: InstrumentDetail
    quality: dict[str, Literal["success", "partial", "unavailable"]]
    company: str
    ticker: str
    period: Period
    question: str | None = None
    provider_mode: str
    model: str
    synthesis_mode: Literal["ai", "deterministic"] = "ai"
    fallback_reason: str | None = None
    skipped_sections: list[str] = Field(default_factory=list)
    scope_note: str | None = None
    metrics: ReportMetrics | None = None
    evidence: dict[int, Evidence]
    limitations: dict[str, list[str]]
    sources: dict[int, Source]


class ReportSummary(Contract):
    report_id: int
    task_id: int
    ticker: str
    company: str
    period: Period
    created_at: datetime
    summary: str | None


class ReportList(Contract):
    items: list[ReportSummary]
    next_before_id: int | None = None


class SavedReport(Contract):
    report_id: int
    task_id: int
    created_at: datetime
    content: ReportContent
