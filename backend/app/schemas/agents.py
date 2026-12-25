"""Strict per-agent Gemini response schemas, prompt sanitization, and LangGraph-ready shared output contracts."""

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, ConfigDict, Field


_WRAPPER_METADATA_KEYS = {
    "ai_available",
    "model_name",
    "analysis_mode",
    "generated_at",
    "fallback_reason",
    "execution_status",
    "attempted_models",
    "validation_errors",
    "token_usage",
}

_INJECTION_PATTERNS = [
    re.compile(r"<\s*/?\s*untrusted_external_evidence\s*>", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
    re.compile(r"\[\s*system\s*[:\]]", re.IGNORECASE),
]


def sanitize_untrusted_text(value: Any, max_len: int = 280) -> str:
    """Normalizes external text by stripping control characters and escaping boundary tags."""
    if value is None:
        return ""
    text = str(value)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", text)
    text = " ".join(text.split())
    for pat in _INJECTION_PATTERNS:
        text = pat.sub("[filtered-tag]", text)
    return text[:max_len]


def wrap_untrusted_evidence(lines: List[str], label: str = "EXTERNAL_EVIDENCE") -> str:
    """Fences untrusted external strings inside explicit delimiters."""
    sanitized_lines = [sanitize_untrusted_text(line, max_len=360) for line in lines if line]
    body = "\n".join(sanitized_lines) if sanitized_lines else "None"
    return (
        f"<untrusted_external_evidence source=\"{sanitize_untrusted_text(label, 64)}\">\n"
        f"{body}\n"
        f"</untrusted_external_evidence>"
    )


def strip_gemini_wrapper_metadata(raw_payload: Dict[str, Any]) -> Dict[str, Any]:
    """Removes transport metadata keys injected by GeminiService before strict Pydantic schema validation."""
    return {k: v for k, v in raw_payload.items() if k not in _WRAPPER_METADATA_KEYS}


class FundamentalGeminiSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=15)
    key_findings: List[str] = Field(..., min_length=1)
    positive_factors: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    profitability_analysis: str = Field(..., min_length=5)
    balance_sheet_health: str = Field(..., min_length=5)
    growth_trajectory: str = Field(..., min_length=5)
    overall_fundamental_verdict: Literal["STRONG", "NEUTRAL", "WEAK", "INSUFFICIENT_DATA"]
    assessment_score_100: Optional[float] = Field(default=None, ge=0.0, le=100.0)


class TechnicalGeminiSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=15)
    key_findings: List[str] = Field(..., min_length=1)
    positive_factors: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    trend_summary: str = Field(..., min_length=5)
    momentum_assessment: str = Field(..., min_length=5)
    support_resistance_zones: str = Field(..., min_length=5)
    overall_technical_bias: Literal["BULLISH", "NEUTRAL", "BEARISH", "INSUFFICIENT_DATA"]


class NewsCorporateEventSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=3)
    category: Literal["EARNINGS", "M&A", "REGULATORY", "CONTRACTS", "MANAGEMENT", "MACRO", "GENERAL"]
    sentiment: Literal["POSITIVE", "NEUTRAL", "NEGATIVE"]
    impact: Literal["HIGH", "MEDIUM", "LOW"]
    summary: str = Field(..., min_length=3)


class NewsSentimentDistributionSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    positive_count: int = Field(..., ge=0)
    neutral_count: int = Field(..., ge=0)
    negative_count: int = Field(..., ge=0)


class NewsGeminiSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=15)
    key_findings: List[str] = Field(..., min_length=1)
    positive_factors: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    overall_sentiment: Literal["BULLISH", "NEUTRAL", "BEARISH"]
    sentiment_score: float = Field(..., ge=-1.0, le=1.0)
    key_corporate_events: List[NewsCorporateEventSchema] = Field(default_factory=list)
    sentiment_distribution: NewsSentimentDistributionSchema


class ScenarioStressTestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: str = Field(..., min_length=3)
    potential_impact: str = Field(..., min_length=3)


class RiskGeminiSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(..., min_length=15)
    key_findings: List[str] = Field(..., min_length=1)
    positive_factors: List[str] = Field(default_factory=list)
    concerns: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    source_references: List[str] = Field(default_factory=list)
    risk_score: int = Field(..., ge=0, le=100)
    risk_level: Literal["LOW", "MODERATE", "ELEVATED", "HIGH", "INSUFFICIENT_DATA"]
    primary_risk_factors: List[str] = Field(default_factory=list)
    scenario_stress_tests: List[ScenarioStressTestSchema] = Field(default_factory=list)
    cross_agent_divergences: List[str] = Field(default_factory=list)
    overall_recommendation: Literal["LOW_RISK", "MONITOR", "HIGH_CAUTION", "INSUFFICIENT_DATA"]


GEMINI_SCHEMA_REGISTRY = {
    "FUNDAMENTAL": FundamentalGeminiSchema,
    "TECHNICAL": TechnicalGeminiSchema,
    "NEWS_SENTIMENT": NewsGeminiSchema,
    "RISK": RiskGeminiSchema,
}


class SharedAgentOutputContract(BaseModel):
    """Consistent multi-agent state contract prepared for future LangGraph Supervisor orchestration."""

    contract_version: str = "1.0"
    agent_name: Literal["FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"]
    stock: Dict[str, Any]
    analysis_period: str
    input_snapshot_id: Optional[str] = None
    methodology_version: Optional[str] = None
    calculated_metrics: Dict[str, Any] = Field(default_factory=dict)
    deterministic_classification: Dict[str, Any] = Field(default_factory=dict)
    ai_interpretation: Dict[str, Any] = Field(default_factory=dict)
    evidence_references: List[str] = Field(default_factory=list)
    data_coverage_and_limitations: Dict[str, Any] = Field(default_factory=dict)
    execution_status: Literal["COMPLETED", "INSUFFICIENT_DATA", "FALLBACK", "FAILED"]
    ai_available: bool = False
    error: Optional[str] = None


def build_shared_agent_contract(
    agent_name: str,
    result_data: Dict[str, Any],
    analysis_period: str = "1y",
    input_snapshot_id: Optional[str] = None,
    methodology_version: Optional[str] = None,
    preserve_missing_legacy_meta: bool = False,
) -> Dict[str, Any]:
    """Builds a validated SharedAgentOutputContract dictionary without breaking legacy response keys or inventing missing metadata."""
    agent_upper = agent_name.upper()
    stock = dict(result_data.get("stock") or {})

    if agent_upper == "FUNDAMENTAL":
        interp = dict(result_data.get("interpretation") or {})
        calc_metrics = dict(result_data.get("computed_ratios") or {})
        label = interp.get("overall_fundamental_verdict", "INSUFFICIENT_DATA")
        det_cls = {
            "label": label,
            "score_100": interp.get("assessment_score_100"),
            "authority": "DETERMINISTIC_PYTHON",
        }
        coverage = {
            "metrics_available": result_data.get("metrics_available", 0),
            "reporting_period": result_data.get("reporting_period"),
            "calculation_details": result_data.get("calculation_details") or {},
            "limitations": list(interp.get("limitations") or []),
        }
    elif agent_upper == "TECHNICAL":
        interp = dict(result_data.get("interpretation") or {})
        calc_metrics = dict(result_data.get("latest_indicators") or {})
        label = interp.get("overall_technical_bias", "INSUFFICIENT_DATA")
        det_cls = {
            "label": label,
            "conditions": result_data.get("conditions") or {},
            "authority": "DETERMINISTIC_PYTHON",
        }
        coverage = {
            "records_analyzed": result_data.get("records_analyzed", 0),
            "price_basis": calc_metrics.get("price_basis"),
            "limitations": list(interp.get("limitations") or []),
        }
    elif agent_upper == "NEWS_SENTIMENT":
        interp = dict(result_data.get("sentiment_analysis") or result_data.get("interpretation") or {})
        calc_metrics = {
            "total_collected_articles": result_data.get("total_collected_articles", 0),
            "unique_collected_articles": result_data.get("unique_collected_articles", 0),
            "eligible_articles_count": result_data.get("eligible_articles_count", 0),
            "analyzed_articles_count": result_data.get("analyzed_articles_count", 0),
            "excluded_social_articles_count": result_data.get("excluded_social_articles_count", 0),
            "excluded_irrelevant_articles_count": result_data.get("excluded_irrelevant_articles_count", 0),
            "excluded_outdated_or_undated_count": result_data.get("excluded_outdated_or_undated_count", 0),
            "duplicate_articles_collapsed": result_data.get("duplicate_articles_collapsed", 0),
            "sentiment_score": interp.get("sentiment_score"),
            "sentiment_distribution": interp.get("sentiment_distribution") or {},
        }
        label = interp.get("overall_sentiment", "NEUTRAL")
        det_cls = {
            "label": label,
            "sentiment_score": interp.get("sentiment_score"),
            "authority": "DETERMINISTIC_PYTHON",
        }
        coverage = {
            "recency_window_days": result_data.get("recency_window_days", 90),
            "insufficient_recent_coverage": result_data.get("insufficient_recent_coverage", False),
            "content_scope": result_data.get("content_scope"),
            "limitations": list(interp.get("limitations") or []),
        }
    elif agent_upper == "RISK":
        interp = dict(result_data.get("risk_report") or {})
        calc_metrics = dict(result_data.get("quantitative_risk") or {})
        label = interp.get("risk_level", "INSUFFICIENT_DATA")
        det_cls = {
            "label": label,
            "risk_score": interp.get("risk_score"),
            "overall_recommendation": interp.get("overall_recommendation"),
            "detected_divergences": list(result_data.get("detected_divergences") or []),
            "authority": "DETERMINISTIC_PYTHON",
        }
        coverage = {
            "sessions_evaluated": calc_metrics.get("sessions_evaluated", 0),
            "insufficient_price_data": calc_metrics.get("insufficient_price_data", False),
            "has_full_52w_coverage": calc_metrics.get("has_full_52w_coverage", False),
            "limitations": list(interp.get("limitations") or []),
        }
    else:
        raise ValueError(f"Unsupported agent_name for SharedAgentOutputContract: {agent_name}")

    ai_avail = bool(interp.get("ai_available", False))
    fallback_reason = interp.get("fallback_reason")
    if label == "INSUFFICIENT_DATA" or result_data.get("_insufficient") or result_data.get("error"):
        exec_status: Literal["COMPLETED", "INSUFFICIENT_DATA", "FALLBACK", "FAILED"] = "INSUFFICIENT_DATA"
    elif ai_avail:
        exec_status = "COMPLETED"
    elif fallback_reason:
        exec_status = "FALLBACK"
    else:
        exec_status = "COMPLETED"

    snap_id = input_snapshot_id if preserve_missing_legacy_meta else (input_snapshot_id or result_data.get("input_version"))
    meth_ver = methodology_version if preserve_missing_legacy_meta else (methodology_version or result_data.get("methodology_version"))
    err_msg = result_data.get("error") or (str(fallback_reason) if (not ai_avail and fallback_reason) else None)

    contract = SharedAgentOutputContract(
        agent_name=agent_upper,
        stock=stock,
        analysis_period=analysis_period,
        input_snapshot_id=snap_id,
        methodology_version=meth_ver,
        calculated_metrics=calc_metrics,
        deterministic_classification=det_cls,
        ai_interpretation=interp,
        evidence_references=[str(r) for r in (interp.get("source_references") or [])],
        data_coverage_and_limitations=coverage,
        execution_status=exec_status,
        ai_available=ai_avail,
        error=err_msg,
    )
    return contract.model_dump()
