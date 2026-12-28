"""Pydantic output schemas for the four research agents.

The supervisor validates every agent result against these models. A result that does not
match is treated like any other failure: it is retried, and finally marked "unavailable".
"""
from typing import Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

MetricValue = Union[int, float, str, None]


class AgentOutput(BaseModel):
    """Fields every agent must return."""
    model_config = ConfigDict(extra="allow")

    status: Literal["success"]
    label: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    metrics: Dict[str, MetricValue] = Field(default_factory=dict)
    insights: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    score: Optional[int] = None


# ---------------- Fundamental ----------------
class Reconciliation(BaseModel):
    metric: str
    calculated: float
    provider: float
    diff_pct: Optional[float] = None
    agrees: bool


class FundamentalOutput(AgentOutput):
    label: Literal["strong", "moderate", "weak"]
    metric_sources: Dict[str, str] = Field(default_factory=dict)
    reconciliation: List[Reconciliation] = Field(default_factory=list)
    profile: Dict[str, Any] = Field(default_factory=dict)


# ---------------- Technical ----------------
class ChartData(BaseModel):
    dates: List[str]
    close: List[Optional[float]]
    sma20: List[Optional[float]]
    sma50: List[Optional[float]]
    ema12: List[Optional[float]]
    rsi14: List[Optional[float]]
    macd: List[Optional[float]]
    macd_signal: List[Optional[float]]


def _require_numeric(metrics: Dict[str, MetricValue], keys) -> Dict[str, MetricValue]:
    for key in keys:
        value = metrics.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"metrics['{key}'] must be a number, got {value!r}")
    return metrics


class TechnicalOutput(AgentOutput):
    label: Literal["uptrend", "downtrend", "sideways"]
    charts: Optional[ChartData] = None

    @field_validator("metrics")
    @classmethod
    def needs_risk_inputs(cls, v):
        return _require_numeric(v, ["volatility annual pct", "max drawdown pct"])


# ---------------- News ----------------
class Article(BaseModel):
    title: str = Field(min_length=1)
    source: str
    date: str
    url: str
    sentiment: Literal["positive", "negative", "neutral"]

    @field_validator("url")
    @classmethod
    def must_be_http_link(cls, v):
        if not v.startswith(("http://", "https://")):
            raise ValueError("article url must start with http:// or https://")
        return v


class NewsOutput(AgentOutput):
    label: Literal["positive", "negative", "neutral", "mixed"]
    counts: Dict[str, int] = Field(default_factory=dict)
    articles: List[Article] = Field(default_factory=list)


# ---------------- Risk ----------------
class RiskOutput(AgentOutput):
    label: Literal["low", "moderate", "high"]
    conflicts: List[str] = Field(default_factory=list)

    @field_validator("metrics")
    @classmethod
    def needs_numbers(cls, v):
        return _require_numeric(v, ["volatility annual pct", "max drawdown pct"])


AGENT_SCHEMAS = {
    "fundamental": FundamentalOutput,
    "technical": TechnicalOutput,
    "news": NewsOutput,
    "risk": RiskOutput,
}