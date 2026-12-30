"""Structured inputs/outputs shared by every agent (Pydantic v2)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AgentStatus(str, Enum):
    SUCCESS = "success"          # everything requested was produced
    PARTIAL = "partial"          # usable, but some inputs/metrics were missing
    FAILED = "failed"            # unexpected error or unusable input
    UNAVAILABLE = "unavailable"  # data source could not be reached; nothing invented


class Metric(BaseModel):
    name: str
    value: Optional[float] = None
    unit: str = ""                                   # "ratio", "%", "x", "price", ...
    kind: Literal["reported", "calculated"] = "calculated"
    note: Optional[str] = None                       # why it is None / how computed


class Finding(BaseModel):
    statement: str
    # The report must distinguish facts, calculated metrics and AI interpretation.
    kind: Literal["fact", "calculated", "interpretation"] = "interpretation"
    severity: Literal["info", "low", "medium", "high"] = "info"
    evidence: list[str] = Field(default_factory=list)   # metric names backing it


class SourceRef(BaseModel):
    title: str
    url: Optional[str] = None
    source_type: Literal["market_data", "financial_statement", "news", "announcement", "other"] = "other"
    published_at: Optional[datetime] = None
    retrieved_at: datetime = Field(default_factory=utcnow)


class AgentOutput(BaseModel):
    agent_name: str
    ticker: str
    status: AgentStatus
    metrics: dict[str, Metric] = Field(default_factory=dict)
    findings: list[Finding] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    artifacts: dict[str, Any] = Field(default_factory=dict)   # chart series, tables
    error: Optional[str] = None
    # True when a failure looks transient (timeout, upstream error) so the supervisor may retry it.
    retryable: bool = False
    generated_at: datetime = Field(default_factory=utcnow)


# ---- fundamental-analysis input -------------------------------------------
class FinancialPeriod(BaseModel):
    """One fiscal year of statement data, in the reporting currency's base units."""
    fiscal_year: int
    revenue: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    total_assets: Optional[float] = None
    total_debt: Optional[float] = None
    total_equity: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    interest_expense: Optional[float] = None
    eps: Optional[float] = None
    shares_outstanding: Optional[float] = None


class FinancialSnapshot(BaseModel):
    ticker: str
    company_name: Optional[str] = None
    sector: Optional[str] = None            # e.g. 'Financial Services' (banks report different statements)
    industry: Optional[str] = None
    currency: Optional[str] = None          # currency of the financial statements
    price_currency: Optional[str] = None    # currency the share price is quoted in
    periods: list[FinancialPeriod] = Field(default_factory=list)
    price: Optional[float] = None
    price_date: Optional[date] = None
    source: Optional[SourceRef] = None


# ---- news input -------------------------------------------------------------
class NewsItem(BaseModel):
    title: str
    url: str
    source_name: Optional[str] = None
    published_at: datetime
    description: Optional[str] = None
