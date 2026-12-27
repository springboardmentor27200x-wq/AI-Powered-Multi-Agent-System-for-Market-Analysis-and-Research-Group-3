"""Cross-Agent Conflict Detection, Grounded Evidence Validation, and Supervisor Synthesis."""

import datetime
import re
from typing import Any, Dict, List, Literal, Optional, Set, Tuple
from pydantic import BaseModel, ConfigDict, Field

from backend.app.schemas.agents import sanitize_untrusted_text, wrap_untrusted_evidence
from backend.app.services.gemini_service import gemini_service
from backend.app.services.provider_governance import classify_source_provenance


class GroundedStatementSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=8, max_length=420)
    evidence_ids: List[str] = Field(..., min_length=1, max_length=6)


class SupervisorSynthesisSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    executive_summary: str = Field(..., min_length=60, max_length=1600)
    integrated_interpretation: str = Field(..., min_length=30, max_length=1200)
    divergence_explanation: str = Field(..., min_length=20, max_length=900)
    key_strengths: List[GroundedStatementSchema] = Field(..., min_length=1, max_length=5)
    key_concerns: List[GroundedStatementSchema] = Field(..., min_length=1, max_length=5)
    uncertainties_and_monitoring: List[GroundedStatementSchema] = Field(..., min_length=1, max_length=5)
    conclusion_narrative: str = Field(..., min_length=30, max_length=1100)


class ConflictEntrySchema(BaseModel):
    conflict_type: str
    participating_agents: List[str]
    relevant_evidence: List[str]
    explanation: str
    significance: Literal["LOW", "MODERATE", "HIGH"]
    applicable_reporting_periods: List[str] = Field(default_factory=list)
    is_error: bool = False


class ConsolidatedResearchReportSchema(BaseModel):
    report_schema_version: str = "1.0"
    company_and_context: Dict[str, Any]
    executive_summary: Dict[str, Any]
    fundamental_analysis: Dict[str, Any]
    technical_analysis: Dict[str, Any]
    news_and_sentiment_analysis: Dict[str, Any]
    risk_assessment: Dict[str, Any]
    cross_agent_findings: Dict[str, Any]
    research_conclusion: Dict[str, Any]
    evidence_and_limitations: Dict[str, Any]


_FORBIDDEN_ADVICE_PATTERN = re.compile(
    r"\b(strong\s+buy|buy\s+now|sell\s+now|recommend\s+(?:buying|selling|holding)|target\s+price|price\s+target|guaranteed\s+return|will\s+reach\s+₹|\bBUY\b|\bSELL\b|\bHOLD\b)\b"
)
_PCT_CLAIM_PATTERN = re.compile(r"(?<!\d)(\d+(?:\.\d+)?)\s*%")
_CURRENCY_NUM_PATTERN = re.compile(r"(?:₹|INR|Rs\.?)\s*(\d+(?:,\d{3})*(?:\.\d+)?)", re.IGNORECASE)
_URL_CLAIM_PATTERN = re.compile(r"https?://[^\s)\"'>]+", re.IGNORECASE)

# Specific qualitative hallucinations prohibited unless directly corroborated in analyzed evidence corpus
_INSTITUTIONAL_ACCUMULATION_PATTERN = re.compile(
    r"\b(institutional\s+accumulation|institutional\s+buying|smart\s+money\s+accumulation|speculative\s+froth|fii\s+buying|dii\s+accumulation)\b",
    re.IGNORECASE,
)
_CASH_FLOW_CLAIM_PATTERN = re.compile(
    r"\b(operating\s+cash\s+flow|free\s+cash\s+flow|cash\s+generation|robust\s+cash\s+flow|strong\s+cash\s+flow|\bfcf\b|\bocf\b)\b",
    re.IGNORECASE,
)
_STRONG_BALANCE_SHEET_PATTERN = re.compile(
    r"\b(strong\s+balance\s+sheet|fortress\s+balance\s+sheet|exceptional\s+balance\s+sheet)\b",
    re.IGNORECASE,
)
_SEGMENT_CLAIM_PATTERNS = [
    ("oil-to-chemicals", re.compile(r"\b(oil[- ]to[- ]chemicals|\bo2c\b)\b", re.IGNORECASE)),
    ("consumer verticals / retail", re.compile(r"\b(consumer[- ]facing\s+verticals|consumer\s+verticals|retail\s+expansion|digital\s+services\s+vertical)\b", re.IGNORECASE)),
    ("new energy execution", re.compile(r"\b(new\s+energy\s+initiatives|green\s+energy\s+execution)\b", re.IGNORECASE)),
    ("telecom tariff", re.compile(r"\b(telecom\s+tariff|arpu\s+expansion)\b", re.IGNORECASE)),
    ("bfsi / it discretionary", re.compile(r"\b(bfsi\s+vertical|client\s+discretionary\s+spend(?:ing)?)\b", re.IGNORECASE)),
]
_GENERIC_PRIOR_CLAIMS = [
    ("competitive pressures", re.compile(r"\b(intense\s+competitive\s+pressures|fierce\s+competition)\b", re.IGNORECASE)),
    ("regulatory watchpoints", re.compile(r"\b(regulatory\s+watchpoints|regulatory\s+overhang)\b", re.IGNORECASE)),
]
_ZERO_CONFLICT_CONTRADICTION_PATTERN = re.compile(
    r"\b(this\s+divergence\s+between|notable\s+divergence\s+between|key\s+cross-agent\s+divergence|agents\s+disagree|conflicting\s+verdicts)\b",
    re.IGNORECASE,
)
_SENTIMENT_OPTIMISM_PATTERN = re.compile(
    r"\b(cautiously\s+optimistic|predominantly\s+bullish\s+sentiment|upbeat\s+media\s+sentiment|strongly\s+positive\s+sentiment)\b",
    re.IGNORECASE,
)


def _collect_allowed_numbers(contracts: Dict[str, Optional[Dict[str, Any]]]) -> Set[float]:
    allowed: Set[float] = {90.0, 95.0, 100.0, 50.0, 200.0, 20.0, 14.0, 52.0, 12.0, 26.0, 9.0, 1.0, 2.0, 5.0}

    def _walk(obj: Any) -> None:
        if isinstance(obj, bool):
            return
        if isinstance(obj, (int, float)):
            allowed.add(abs(float(obj)))
        elif isinstance(obj, dict):
            for v in obj.values():
                _walk(v)
        elif isinstance(obj, list):
            for v in obj:
                _walk(v)

    for c in contracts.values():
        if c:
            _walk(c.get("calculated_metrics"))
            _walk(c.get("deterministic_classification"))
            _walk(c.get("data_coverage_and_limitations"))
    return allowed


def _metric_fmt(metrics: Dict[str, Any], key: str) -> str:
    val = metrics.get(key)
    if isinstance(val, dict):
        if val.get("is_provisional") and val.get("formatted"):
            return str(val["formatted"])
        if val.get("formatted") is not None:
            return str(val["formatted"])
        if val.get("value") is not None:
            return str(val["value"])
    elif val is not None:
        return str(val)
    return "Not Available"


def _metric_val(metrics: Dict[str, Any], key: str) -> Optional[float]:
    val = metrics.get(key)
    if isinstance(val, dict):
        if val.get("is_provisional"):
            return None
        raw = val.get("value")
        return float(raw) if raw is not None else None
    if val is not None and isinstance(val, (int, float)):
        return float(val)
    return None


def _is_metric_usable(metrics: Dict[str, Any], key: str) -> bool:
    val = metrics.get(key)
    if isinstance(val, dict):
        if val.get("is_provisional") or val.get("unavailable_reason"):
            return False
        return val.get("value") is not None
    return val is not None


def detect_cross_agent_conflicts(
    fund_contract: Optional[Dict[str, Any]],
    tech_contract: Optional[Dict[str, Any]],
    sent_contract: Optional[Dict[str, Any]],
    risk_contract: Optional[Dict[str, Any]],
    analysis_period: str = "1y",
) -> List[Dict[str, Any]]:
    """
    Deterministic cross-agent conflict and time-horizon divergence analyzer.
    Distinguishes analytical tensions from errors and preserves horizon context.
    """
    conflicts: List[Dict[str, Any]] = []

    f_cls = (fund_contract or {}).get("deterministic_classification") or {}
    t_cls = (tech_contract or {}).get("deterministic_classification") or {}
    s_cls = (sent_contract or {}).get("deterministic_classification") or {}
    r_cls = (risk_contract or {}).get("deterministic_classification") or {}

    f_metrics = (fund_contract or {}).get("calculated_metrics") or {}
    t_metrics = (tech_contract or {}).get("calculated_metrics") or {}
    r_metrics = (risk_contract or {}).get("calculated_metrics") or {}
    f_cov = (fund_contract or {}).get("data_coverage_and_limitations") or {}
    s_cov = (sent_contract or {}).get("data_coverage_and_limitations") or {}

    f_label = str(f_cls.get("label") or "INSUFFICIENT_DATA").upper()
    t_label = str(t_cls.get("label") or "INSUFFICIENT_DATA").upper()
    s_label = str(s_cls.get("label") or "NEUTRAL").upper()
    s_score = s_cls.get("sentiment_score")
    r_label = str(r_cls.get("label") or "INSUFFICIENT_DATA").upper()
    r_score = r_cls.get("risk_score")

    fund_period = str(f_cov.get("reporting_period") or "Latest FY/TTM")
    news_window = f"Trailing {s_cov.get('recency_window_days', 90)}d"
    market_window = f"Period {analysis_period.upper()}"

    if f_label == "STRONG" and t_label == "BEARISH":
        conflicts.append({
            "conflict_type": "FUNDAMENTAL_VS_TECHNICAL_DIVERGENCE",
            "participating_agents": ["FUNDAMENTAL", "TECHNICAL"],
            "relevant_evidence": [
                f"Fundamental verdict={f_label} (score={f_cls.get('score_100')}/100, OPM={_metric_fmt(f_metrics, 'operating_margin')}, ROE={_metric_fmt(f_metrics, 'roe')})",
                f"Technical posture={t_label} (RSI14={t_metrics.get('rsi_14', 'N/A')}, Close=₹{t_metrics.get('close', 'N/A')} vs SMA200=₹{t_metrics.get('sma_200', 'N/A')})",
            ],
            "explanation": (
                "Financial statement profitability and balance sheet quality remain STRONG over trailing fiscal periods, "
                "whereas medium-term market price structure shows BEARISH momentum. This reflects a time-horizon and market-sentiment divergence rather than a data fault."
            ),
            "significance": "HIGH",
            "applicable_reporting_periods": [fund_period, market_window],
            "is_error": False,
        })
    elif f_label == "WEAK" and t_label == "BULLISH":
        conflicts.append({
            "conflict_type": "VALUATION_OR_PRICE_MOMENTUM_DIVERGENCE",
            "participating_agents": ["FUNDAMENTAL", "TECHNICAL"],
            "relevant_evidence": [
                f"Fundamental verdict={f_label} (score={f_cls.get('score_100')}/100)",
                f"Technical posture={t_label} (Close=₹{t_metrics.get('close', 'N/A')}, RSI14={t_metrics.get('rsi_14', 'N/A')})",
            ],
            "explanation": (
                "Equity price trend is BULLISH despite WEAK underlying financial statement fundamentals, indicating market expectations "
                "or momentum outpacing reported profitability/solvency metrics."
            ),
            "significance": "HIGH",
            "applicable_reporting_periods": [fund_period, market_window],
            "is_error": False,
        })

    if (s_label == "POSITIVE" or (s_score is not None and float(s_score) >= 0.25)) and r_label in ("ELEVATED", "HIGH"):
        conflicts.append({
            "conflict_type": "SENTIMENT_VS_RISK_TENSION",
            "participating_agents": ["NEWS_SENTIMENT", "RISK"],
            "relevant_evidence": [
                f"News Sentiment={s_label} (score={s_score})",
                f"Risk Assessment={r_label} (score={r_score}/100, 20d Vol={r_metrics.get('volatility_20d_pct', 'N/A')}%, Max Drawdown={r_metrics.get('max_drawdown_pct', 'N/A')}%)",
            ],
            "explanation": (
                "Recent 90-day media sentiment is predominantly positive, yet quantitative volatility, historical drawdowns, or balance-sheet leverage indicate ELEVATED/HIGH risk."
            ),
            "significance": "MODERATE",
            "applicable_reporting_periods": [news_window, market_window],
            "is_error": False,
        })

    opm = _metric_val(f_metrics, "operating_margin")
    cr = _metric_val(f_metrics, "current_ratio")
    de = _metric_val(f_metrics, "debt_to_equity")
    if (opm is not None and opm >= 12.0 or f_label == "STRONG") and ((cr is not None and cr < 1.0) or (de is not None and de > 1.2)):
        reasons = []
        if cr is not None and cr < 1.0:
            reasons.append(f"Current Ratio={cr}x (<1.0x)")
        if de is not None and de > 1.2:
            reasons.append(f"Debt-to-Equity={de}x (>1.2x)")
        conflicts.append({
            "conflict_type": "PROFITABILITY_VS_LIQUIDITY_TENSION",
            "participating_agents": ["FUNDAMENTAL", "RISK"],
            "relevant_evidence": [
                f"Operating Margin={_metric_fmt(f_metrics, 'operating_margin')}, Fundamental Verdict={f_label}",
                ", ".join(reasons),
            ],
            "explanation": (
                "Operating profitability remains solid, but balance sheet liquidity coverage or financial leverage ratios signal elevated working-capital or debt servicing sensitivity."
            ),
            "significance": "MODERATE",
            "applicable_reporting_periods": [fund_period],
            "is_error": False,
        })

    if t_label == "BULLISH" and f_label == "INSUFFICIENT_DATA":
        conflicts.append({
            "conflict_type": "MOMENTUM_WITHOUT_FUNDAMENTAL_COVERAGE",
            "participating_agents": ["TECHNICAL", "FUNDAMENTAL"],
            "relevant_evidence": [
                f"Technical trend={t_label} across {market_window}",
                f"Fundamental metrics_available={f_cov.get('metrics_available', 0)} ({f_label})",
            ],
            "explanation": (
                "Market price action exhibits bullish technical alignment, but stored compatible financial statement metrics are currently insufficient to confirm fundamental durability."
            ),
            "significance": "MODERATE",
            "applicable_reporting_periods": [market_window, fund_period],
            "is_error": False,
        })

    return conflicts


def _build_evidence_registry(
    contracts: Dict[str, Optional[Dict[str, Any]]],
    conflicts: List[Dict[str, Any]],
    source_provenance: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Dict[str, Any]], str, int]:
    """
    Constructs an exact registry of valid evidence IDs mapped to category + human-readable payload,
    plus a normalized corpus of analyzed article/document text for grounding checks.
    Returns: (registry, corpus_text_lower, substantive_doc_count)
    """
    registry: Dict[str, Dict[str, Any]] = {}
    corpus_parts: List[str] = []
    prov = source_provenance or {}

    f_c = contracts.get("FUNDAMENTAL") or {}
    t_c = contracts.get("TECHNICAL") or {}
    s_c = contracts.get("NEWS_SENTIMENT") or {}
    r_c = contracts.get("RISK") or {}

    f_metrics = f_c.get("calculated_metrics") or {}
    for k in (
        "gross_profit_margin",
        "operating_margin",
        "net_profit_margin",
        "roe",
        "roa",
        "debt_to_equity",
        "current_ratio",
        "revenue_growth",
        "net_income_growth",
        "pe_ratio",
        "pb_ratio",
        "operating_cash_flow",
        "free_cash_flow",
    ):
        if _is_metric_usable(f_metrics, k):
            registry[f"metric:{k}"] = {"category": "fundamental_metric", "value": _metric_fmt(f_metrics, k)}

    f_cls = f_c.get("deterministic_classification") or {}
    if f_cls.get("label"):
        registry["classification:fundamental"] = {
            "category": "classification",
            "label": f_cls.get("label"),
            "score_100": f_cls.get("score_100"),
        }
    registry["limitation:fundamental_coverage"] = {
        "category": "limitation",
        "summary": "; ".join((f_c.get("data_coverage_and_limitations") or {}).get("limitations") or ["Fiscal reporting scope boundaries"]),
    }

    t_metrics = t_c.get("calculated_metrics") or {}
    for k in (
        "close",
        "rsi_14",
        "macd",
        "macd_signal",
        "macd_histogram",
        "sma_20",
        "sma_50",
        "sma_200",
        "volatility_20d",
        "support",
        "resistance",
    ):
        if t_metrics.get(k) is not None:
            registry[f"indicator:{k}"] = {"category": "technical_indicator", "value": t_metrics.get(k)}

    t_cls = t_c.get("deterministic_classification") or {}
    if t_cls.get("label"):
        registry["classification:technical"] = {"category": "classification", "label": t_cls.get("label")}
    registry["limitation:technical_coverage"] = {
        "category": "limitation",
        "summary": "; ".join((t_c.get("data_coverage_and_limitations") or {}).get("limitations") or ["Historical EOD price series coverage"]),
    }

    s_metrics = s_c.get("calculated_metrics") or {}
    if s_metrics.get("sentiment_score") is not None:
        registry["metric:sentiment_score"] = {"category": "sentiment_metric", "value": s_metrics.get("sentiment_score")}
    if s_metrics.get("analyzed_articles_count") is not None:
        registry["metric:analyzed_articles_count"] = {"category": "sentiment_metric", "value": s_metrics.get("analyzed_articles_count")}
    s_cls = s_c.get("deterministic_classification") or {}
    if s_cls.get("label"):
        registry["classification:news_sentiment"] = {"category": "classification", "label": s_cls.get("label")}
    registry["limitation:news_coverage"] = {
        "category": "limitation",
        "summary": "; ".join((s_c.get("data_coverage_and_limitations") or {}).get("limitations") or ["Headline/excerpt scope only"]),
    }

    for art in (prov.get("analyzed_news_inventory") or []):
        aid = art.get("evidence_id") or (f"article:{art.get('id')}" if art.get("id") is not None else None)
        if aid:
            registry[aid] = {
                "category": "news_article",
                "headline": art.get("headline") or "",
                "source_name": art.get("source_name") or "",
                "published_at": art.get("published_at"),
            }
            corpus_parts.append(str(art.get("headline") or ""))
            corpus_parts.append(str(art.get("excerpt") or ""))

    r_metrics = r_c.get("calculated_metrics") or {}
    for k in ("risk_score", "volatility_20d_pct", "max_drawdown_pct", "var_95_daily_pct"):
        if r_metrics.get(k) is not None:
            registry[f"metric:{k}"] = {"category": "risk_metric", "value": r_metrics.get(k)}
    r_cls = r_c.get("deterministic_classification") or {}
    if r_cls.get("label"):
        registry["classification:risk"] = {
            "category": "classification",
            "label": r_cls.get("label"),
            "risk_score": r_cls.get("risk_score"),
        }
    registry["limitation:risk_model"] = {
        "category": "limitation",
        "summary": "Rule-based historical risk score; not a probabilistic forecast of future investment loss.",
    }

    docs_inv = prov.get("documents_inventory") or []
    substantive_doc_count = 0
    for doc in docs_inv:
        if doc.get("is_substantive_extraction"):
            substantive_doc_count += 1
            did = doc.get("evidence_id") or (f"doc:{doc.get('id')}" if doc.get("id") is not None else None)
            if did:
                registry[did] = {"category": "extracted_document", "title": doc.get("title") or ""}
                corpus_parts.append(str(doc.get("title") or ""))

    if substantive_doc_count == 0:
        registry["limitation:documents_metadata_only"] = {
            "category": "limitation",
            "summary": "Stored corporate documents lack substantively extracted full PDF text; only structured financial metrics and EOD prices were analyzed quantitatively.",
        }

    for c in conflicts:
        ctype = c.get("conflict_type")
        if ctype:
            registry[f"conflict:{ctype}"] = {"category": "conflict", "agents": c.get("participating_agents") or []}

    # Also allow headline corporate events returned directly by News agent if grounded in DB news
    for ev in ((s_c.get("ai_interpretation") or {}).get("key_corporate_events") or []):
        corpus_parts.append(str(ev))

    return registry, " ".join(corpus_parts).lower(), substantive_doc_count


def _build_source_transparency(
    contracts: Dict[str, Optional[Dict[str, Any]]],
    agent_statuses: Dict[str, Dict[str, Any]],
    source_provenance: Optional[Dict[str, Any]],
    evidence_registry: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    prov = source_provenance or {}
    docs_inv = prov.get("documents_inventory") or []
    news_inv = prov.get("analyzed_news_inventory") or []
    news_funnel = prov.get("news_funnel") or {}
    f_sources = prov.get("financial_metrics_sources") or {}
    m_meta = prov.get("market_price_meta") or {}

    stored_docs = len(docs_inv)
    retrieved_docs = sum(1 for d in docs_inv if d.get("extraction_status") in ("SUCCESS", "PARTIAL"))
    substantive_docs = sum(1 for d in docs_inv if d.get("is_substantive_extraction"))
    metadata_only_docs = sum(
        1 for d in docs_inv if d.get("extraction_status") in ("SUCCESS", "PARTIAL") and not d.get("is_substantive_extraction")
    )
    unavailable_docs = stored_docs - retrieved_docs

    observed_sources: List[str] = []
    if m_meta.get("source"):
        observed_sources.append(str(m_meta["source"]))
    observed_sources.extend(str(s) for s in (f_sources.get("source_names") or []) if s)
    observed_sources.extend(str(d.get("title") or "") for d in docs_inv if d.get("title"))
    observed_sources.extend(str(n.get("source_name") or "") for n in news_inv if n.get("source_name"))
    for c_item in (contracts or {}).values():
        if c_item:
            observed_sources.extend(str(r) for r in (c_item.get("evidence_references") or []) if r)

    prov_status = classify_source_provenance(observed_sources)
    is_synthetic = prov_status["is_synthetic_demo"]
    synthetic_disclosure = (
        "Synthetic Demonstration Data Notice: Underlying equity prices, metrics, news headlines, and/or filings in this snapshot "
        "contain clearly labelled synthetic demonstration fixtures (synthetic_demo_fixture / [Synthetic Demo]) with external feeds disabled."
        if is_synthetic
        else None
    )

    return {
        "stored_source_references_count": stored_docs + len(news_inv) + (1 if m_meta.get("all_prices_count") else 0) + (1 if f_sources.get("metrics_row_count") else 0),
        "data_provenance_mode": prov_status["data_mode"],
        "is_synthetic_demo": is_synthetic,
        "synthetic_data_disclosure": synthetic_disclosure,
        "documents": {
            "stored_count": stored_docs,
            "retrieved_status_count": retrieved_docs,
            "substantively_extracted_count": substantive_docs,
            "metadata_placeholder_count": metadata_only_docs,
            "unavailable_or_failed_count": unavailable_docs,
            "items": docs_inv,
            "note": (
                "Full PDF text substantively extracted."
                if substantive_docs > 0
                else "No substantively extracted corporate PDF filing text available; stored records reflect official filing metadata/URLs or unavailable documents."
            ),
        },
        "financial_data_used": {
            "metrics_row_count": f_sources.get("metrics_row_count", 0),
            "periods": f_sources.get("periods") or [],
            "market_prices": m_meta,
        },
        "news_articles_analyzed": {
            "raw_collected": news_funnel.get("raw_collected", 0),
            "unique_collected": news_funnel.get("unique_collected", 0),
            "eligible_recent": news_funnel.get("eligible_recent", 0),
            "analyzed_count": news_funnel.get("analyzed_count", len(news_inv)),
            "items": news_inv,
        },
        "supervisor_inputs_supplied": {
            "specialist_agents_included": [k for k in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK") if agent_statuses.get(k)],
            "evidence_registry_keys_count": len(evidence_registry),
            "available_evidence_ids": sorted(evidence_registry.keys())[:40],
        },
    }


def _build_deterministic_supervisor_synthesis(
    stock_identity: Dict[str, Any],
    analysis_period: str,
    workflow_status: str,
    contracts: Dict[str, Optional[Dict[str, Any]]],
    conflicts: List[Dict[str, Any]],
    evidence_registry: Dict[str, Dict[str, Any]],
    source_transparency: Dict[str, Any],
) -> Dict[str, Any]:
    name = stock_identity.get("company_name") or stock_identity.get("ticker") or "Target Company"
    ticker = stock_identity.get("ticker") or ""
    exchange = stock_identity.get("exchange") or "NSE"

    f_c = contracts.get("FUNDAMENTAL") or {}
    t_c = contracts.get("TECHNICAL") or {}
    s_c = contracts.get("NEWS_SENTIMENT") or {}
    r_c = contracts.get("RISK") or {}

    f_cls = f_c.get("deterministic_classification") or {}
    t_cls = t_c.get("deterministic_classification") or {}
    s_cls = s_c.get("deterministic_classification") or {}
    r_cls = r_c.get("deterministic_classification") or {}

    f_m = f_c.get("calculated_metrics") or {}
    t_m = t_c.get("calculated_metrics") or {}
    s_m = s_c.get("calculated_metrics") or {}
    r_m = r_c.get("calculated_metrics") or {}

    f_cov = f_c.get("data_coverage_and_limitations") or {}
    t_cov = t_c.get("data_coverage_and_limitations") or {}
    s_cov = s_c.get("data_coverage_and_limitations") or {}

    f_lbl = f_cls.get("label", "UNAVAILABLE")
    f_score = f_cls.get("score_100")
    t_lbl = t_cls.get("label", "UNAVAILABLE")
    s_lbl = s_cls.get("label", "UNAVAILABLE")
    s_score = s_cls.get("sentiment_score")
    r_lbl = r_cls.get("label", "UNAVAILABLE")
    r_score = r_cls.get("risk_score")

    # Build quantitative Executive Summary strictly from verified metrics
    fund_bits = []
    if _is_metric_usable(f_m, "operating_margin"):
        fund_bits.append(f"operating margin {_metric_fmt(f_m, 'operating_margin')}")
    if _is_metric_usable(f_m, "net_profit_margin"):
        fund_bits.append(f"net margin {_metric_fmt(f_m, 'net_profit_margin')}")
    if _is_metric_usable(f_m, "roe"):
        fund_bits.append(f"ROE {_metric_fmt(f_m, 'roe')}")
    if _is_metric_usable(f_m, "revenue_growth"):
        fund_bits.append(f"revenue growth {_metric_fmt(f_m, 'revenue_growth')}")
    if _is_metric_usable(f_m, "net_income_growth"):
        fund_bits.append(f"net income growth {_metric_fmt(f_m, 'net_income_growth')}")
    if _is_metric_usable(f_m, "debt_to_equity"):
        fund_bits.append(f"D/E {_metric_fmt(f_m, 'debt_to_equity')}")
    if _is_metric_usable(f_m, "current_ratio"):
        fund_bits.append(f"current ratio {_metric_fmt(f_m, 'current_ratio')}")
    if _is_metric_usable(f_m, "pe_ratio"):
        fund_bits.append(f"P/E {_metric_fmt(f_m, 'pe_ratio')}")
    if _is_metric_usable(f_m, "pb_ratio"):
        fund_bits.append(f"P/B {_metric_fmt(f_m, 'pb_ratio')}")

    f_period = f_cov.get("reporting_period") or "latest available filings"
    f_score_txt = f" ({f_score}/100)" if f_score is not None else ""
    f_detail = (", ".join(fund_bits[:6])) if fund_bits else "insufficient comparable ratio coverage"

    close_val = t_m.get("close")
    rsi_val = t_m.get("rsi_14")
    sma50 = t_m.get("sma_50")
    sma200 = t_m.get("sma_200")
    t_bits = []
    if close_val is not None:
        t_bits.append(f"last close ₹{close_val}")
    if rsi_val is not None:
        t_bits.append(f"RSI-14 at {rsi_val}")
    if sma50 is not None:
        t_bits.append(f"SMA-50 ₹{sma50}")
    if sma200 is not None:
        t_bits.append(f"SMA-200 ₹{sma200}")
    price_basis = t_cov.get("price_basis") or "adjusted close"
    t_detail = (", ".join(t_bits)) if t_bits else "limited price history"

    analyzed_cnt = s_m.get("analyzed_articles_count", 0)
    s_score_txt = f"{float(s_score):+0.2f}" if s_score is not None else "N/A"
    vol20 = r_m.get("volatility_20d_pct")
    mdd = r_m.get("max_drawdown_pct")
    var95 = r_m.get("var_95_daily_pct")
    r_bits = []
    if vol20 is not None:
        r_bits.append(f"20d annualized volatility {vol20}%")
    if mdd is not None:
        r_bits.append(f"max drawdown {mdd}%")
    if var95 is not None:
        r_bits.append(f"daily 95% VaR {var95}%")
    r_detail = (", ".join(r_bits)) if r_bits else "partial quantitative risk coverage"

    docs_sub = (source_transparency.get("documents") or {}).get("substantively_extracted_count", 0)
    lim_bits = []
    if docs_sub == 0:
        lim_bits.append("stored corporate filings lack substantively extracted PDF text")
    roa_m = f_m.get("roa") or {}
    if isinstance(roa_m, dict) and roa_m.get("is_provisional"):
        lim_bits.append("ROA is marked provisional/excluded due to scope mismatch")
    lim_sentence = f" Key data limitation: {'; '.join(lim_bits)}." if lim_bits else ""
    wf_note = "" if workflow_status == "COMPLETED" else f" (Workflow status: {workflow_status}.)"

    exec_summary = (
        f"For {name} ({exchange}: {ticker}) over the {analysis_period.upper()} window{wf_note}, Fundamental analysis is "
        f"{f_lbl}{f_score_txt} across {f_period} with {f_detail}. Technical momentum is {t_lbl} ({price_basis} basis; {t_detail}). "
        f"Trailing {s_cov.get('recency_window_days', 90)}-day News Sentiment is {s_lbl} (score {s_score_txt} across {analyzed_cnt} analyzed articles), "
        f"while rule-based Risk is {r_lbl} ({r_score if r_score is not None else 'N/A'}/100; {r_detail}).{lim_sentence}"
    )

    if conflicts:
        conflict_names = ", ".join(c["conflict_type"].lower().replace("_", " ") for c in conflicts)
        integrated_interp = (
            f"Multi-horizon synthesis identifies {len(conflicts)} rule-based analytical tension(s) ({conflict_names}). "
            f"Fundamental scoring ({f_lbl}) reflects historical fiscal statements ({f_period}), whereas Technical ({t_lbl}) and "
            f"News Sentiment ({s_lbl}) capture {analysis_period.upper()} market pricing and 90-day headline flow."
        )
        divergence_text = (
            f"{len(conflicts)} rule-based divergence(s) detected: "
            + " ".join(
                f"[{' & '.join(c['participating_agents'])}] {c['explanation']}"
                for c in conflicts
            )
        )
    else:
        integrated_interp = (
            f"No rule-based cross-agent conflicts were detected between Fundamental ({f_lbl}), Technical ({t_lbl}), "
            f"News Sentiment ({s_lbl}), and Risk ({r_lbl}). Complementary horizons remain distinct: fiscal ratios reflect "
            f"trailing reported statements, technical indicators track {analysis_period.upper()} EOD price structure, and sentiment reflects 90-day media headlines."
        )
        divergence_text = (
            "No rule-based cross-agent conflicts were detected across the four specialist modules. "
            "Each module evaluates a distinct analytical time horizon rather than contradicting another lens."
        )

    strengths: List[Dict[str, Any]] = []
    if _is_metric_usable(f_m, "operating_margin") and (_metric_val(f_m, "operating_margin") or 0) >= 12.0:
        strengths.append({
            "text": f"Operating profitability stands at {_metric_fmt(f_m, 'operating_margin')} with net profit margin at {_metric_fmt(f_m, 'net_profit_margin')} ({f_period})."
            if _is_metric_usable(f_m, "net_profit_margin")
            else f"Operating profitability stands at {_metric_fmt(f_m, 'operating_margin')} ({f_period}).",
            "evidence_ids": [eid for eid in ("metric:operating_margin", "metric:net_profit_margin") if eid in evidence_registry],
        })
    if _is_metric_usable(f_m, "roe") and (_metric_val(f_m, "roe") or 0) >= 12.0:
        strengths.append({
            "text": f"Return on Equity is {_metric_fmt(f_m, 'roe')} alongside revenue growth of {_metric_fmt(f_m, 'revenue_growth')}."
            if _is_metric_usable(f_m, "revenue_growth")
            else f"Return on Equity measures {_metric_fmt(f_m, 'roe')}.",
            "evidence_ids": [eid for eid in ("metric:roe", "metric:revenue_growth") if eid in evidence_registry],
        })
    if r_lbl in ("LOW", "MODERATE") and "metric:risk_score" in evidence_registry:
        strengths.append({
            "text": f"Composite rule-based risk score is {r_score}/100 ({r_lbl}), bounded by {mdd}% historical max drawdown."
            if mdd is not None
            else f"Composite rule-based risk score remains {r_score}/100 ({r_lbl}).",
            "evidence_ids": [eid for eid in ("metric:risk_score", "metric:max_drawdown_pct") if eid in evidence_registry],
        })
    if not strengths:
        fallback_eid = "classification:fundamental" if "classification:fundamental" in evidence_registry else next(iter(evidence_registry), "limitation:risk_model")
        strengths.append({
            "text": f"Deterministic quantitative checks completed with Fundamental verdict {f_lbl} and Technical bias {t_lbl}.",
            "evidence_ids": [fallback_eid],
        })

    concerns: List[Dict[str, Any]] = []
    if mdd is not None and mdd >= 15.0 and "metric:max_drawdown_pct" in evidence_registry:
        concerns.append({
            "text": f"Historical {analysis_period.upper()} drawdown reached {mdd}% with 20-day annualized volatility of {vol20}%."
            if vol20 is not None
            else f"Historical {analysis_period.upper()} maximum drawdown reached {mdd}%.",
            "evidence_ids": [eid for eid in ("metric:max_drawdown_pct", "metric:volatility_20d_pct") if eid in evidence_registry],
        })
    if _is_metric_usable(f_m, "current_ratio") and (_metric_val(f_m, "current_ratio") or 99) < 1.25:
        concerns.append({
            "text": f"Short-term liquidity ratio is relatively tight at {_metric_fmt(f_m, 'current_ratio')} alongside debt-to-equity of {_metric_fmt(f_m, 'debt_to_equity')}."
            if _is_metric_usable(f_m, "debt_to_equity")
            else f"Short-term liquidity current ratio stands at {_metric_fmt(f_m, 'current_ratio')}.",
            "evidence_ids": [eid for eid in ("metric:current_ratio", "metric:debt_to_equity") if eid in evidence_registry],
        })
    if _is_metric_usable(f_m, "pe_ratio") and (_metric_val(f_m, "pe_ratio") or 0) >= 24.0:
        concerns.append({
            "text": f"Valuation multiples trade at P/E {_metric_fmt(f_m, 'pe_ratio')} and P/B {_metric_fmt(f_m, 'pb_ratio')}, requiring sustained earnings delivery."
            if _is_metric_usable(f_m, "pb_ratio")
            else f"Price-to-earnings multiple stands at {_metric_fmt(f_m, 'pe_ratio')}.",
            "evidence_ids": [eid for eid in ("metric:pe_ratio", "metric:pb_ratio") if eid in evidence_registry],
        })
    if t_lbl == "NEUTRAL" and "indicator:rsi_14" in evidence_registry:
        concerns.append({
            "text": f"Technical momentum lacks directional conviction (bias {t_lbl}; RSI-14 at {rsi_val}, Close ₹{close_val}).",
            "evidence_ids": [eid for eid in ("classification:technical", "indicator:rsi_14", "indicator:close") if eid in evidence_registry],
        })
    if not concerns:
        concerns.append({
            "text": f"Overall quantitative risk profile is rated {r_lbl} ({r_score}/100) requiring ongoing volatility monitoring.",
            "evidence_ids": ["classification:risk" if "classification:risk" in evidence_registry else "limitation:risk_model"],
        })

    uncertainties: List[Dict[str, Any]] = []
    if "limitation:documents_metadata_only" in evidence_registry:
        uncertainties.append({
            "text": "Stored corporate document records lack full extracted PDF text; segment-level operational commentary could not be verified from filings.",
            "evidence_ids": ["limitation:documents_metadata_only"],
        })
    if "limitation:fundamental_coverage" in evidence_registry:
        uncertainties.append({
            "text": "Monitor upcoming quarterly financial disclosures to expand compatible trailing statements and update TTM/valuation ratios.",
            "evidence_ids": ["limitation:fundamental_coverage"],
        })
    if "limitation:news_coverage" in evidence_registry:
        uncertainties.append({
            "text": f"News sentiment (score {s_score_txt}) is derived strictly from {analyzed_cnt} trailing headline/excerpt records rather than full-text articles.",
            "evidence_ids": [eid for eid in ("metric:analyzed_articles_count", "limitation:news_coverage") if eid in evidence_registry],
        })

    conclusion_text = (
        f"Across verified quantitative and headline inputs, {name} registers {f_lbl} fundamentals ({f_score if f_score is not None else 'N/A'}/100), "
        f"{t_lbl} technical bias, {s_lbl} 90-day news sentiment, and {r_lbl} quantitative risk ({r_score if r_score is not None else 'N/A'}/100). "
        f"Analysts should treat qualitative gaps—including {'unextracted PDF filing content' if docs_sub == 0 else 'macro sensitivity'} and rule-based indicator assumptions—as open research watchpoints requiring primary-filing verification."
    )

    return {
        "executive_summary": exec_summary,
        "integrated_interpretation": integrated_interp,
        "divergence_explanation": divergence_text,
        "key_strengths": strengths[:4],
        "key_concerns": concerns[:4],
        "uncertainties_and_monitoring": uncertainties[:4],
        "conclusion_narrative": conclusion_text,
    }


def _extract_statement_texts(items: Any) -> str:
    parts: List[str] = []
    for x in (items or []):
        if isinstance(x, dict):
            parts.append(str(x.get("text") or ""))
        else:
            parts.append(str(x))
    return " ".join(parts)


def _validate_supervisor_synthesis(
    raw: Dict[str, Any],
    contracts: Optional[Dict[str, Optional[Dict[str, Any]]]] = None,
    conflicts: Optional[List[Dict[str, Any]]] = None,
    evidence_registry: Optional[Dict[str, Dict[str, Any]]] = None,
    corpus_text_lower: str = "",
) -> Tuple[bool, Optional[str]]:
    if not isinstance(raw, dict) or not raw.get("ai_available", False):
        return False, raw.get("fallback_reason") if isinstance(raw, dict) else "Gemini unavailable"

    conflicts = conflicts or []
    registry = evidence_registry or {}

    try:
        validated_model = SupervisorSynthesisSchema.model_validate({
            k: raw.get(k)
            for k in (
                "executive_summary",
                "integrated_interpretation",
                "divergence_explanation",
                "key_strengths",
                "key_concerns",
                "uncertainties_and_monitoring",
                "conclusion_narrative",
            )
        })
    except Exception as exc:
        return False, f"Invalid grounded supervisor synthesis structure: {exc}"

    combined = " ".join([
        validated_model.executive_summary,
        validated_model.integrated_interpretation,
        validated_model.divergence_explanation,
        validated_model.conclusion_narrative,
        _extract_statement_texts(raw.get("key_strengths")),
        _extract_statement_texts(raw.get("key_concerns")),
        _extract_statement_texts(raw.get("uncertainties_and_monitoring")),
    ])

    if _FORBIDDEN_ADVICE_PATTERN.search(combined):
        return False, "Rejected AI synthesis containing prohibited BUY/SELL/HOLD recommendation or price prediction language."

    # 1. Zero-conflict consistency guard
    div_and_interp = f"{validated_model.divergence_explanation} {validated_model.integrated_interpretation}"
    if len(conflicts) == 0 and _ZERO_CONFLICT_CONTRADICTION_PATTERN.search(div_and_interp):
        return False, "Rejected AI synthesis inventing cross-agent divergences when 0 rule-based conflicts were detected."

    # 2. Grounded statement ID validation + category compatibility checks
    f_c = (contracts or {}).get("FUNDAMENTAL") or {}
    f_label = str((f_c.get("deterministic_classification") or {}).get("label") or "").upper()
    s_c = (contracts or {}).get("NEWS_SENTIMENT") or {}
    s_label = str((s_c.get("deterministic_classification") or {}).get("label") or "").upper()
    t_c = (contracts or {}).get("TECHNICAL") or {}
    r_c = (contracts or {}).get("RISK") or {}

    # Reject hallucinated false-unavailability claims when authoritative metrics/articles exist
    f_m = f_c.get("calculated_metrics") or {}
    has_quant = any(_is_metric_usable(f_m, k) for k in ("operating_margin", "net_profit_margin", "roe", "debt_to_equity", "pe_ratio"))
    if has_quant and re.search(r"\b(fundamental.*?(?:currently\s+unavailable|unquantified)|(?:operating\s+margin|roe|pe\s+ratio).*?currently\s+unavailable)\b", combined, re.IGNORECASE):
        return False, "Rejected AI synthesis falsely claiming available fundamental metrics are unavailable."
    s_cnt = (s_c.get("calculated_metrics") or {}).get("analyzed_articles_count")
    if isinstance(s_cnt, int) and s_cnt > 0 and re.search(r"\banalyzed\s+articles\s+count\s+of\s+0\b", combined, re.IGNORECASE):
        return False, "Rejected AI synthesis claiming analyzed articles count of 0 when articles were analyzed."
    if (r_c.get("calculated_metrics") or {}).get("risk_score") is not None and re.search(r"\brisk\s+score.*?currently\s+unavailable\b", combined, re.IGNORECASE):
        return False, "Rejected AI synthesis falsely claiming available risk metrics are unavailable."
    if (t_c.get("calculated_metrics") or {}).get("close") is not None and re.search(r"\btechnical.*?(?:unquantified|close\s+price.*?currently\s+unavailable)\b", combined, re.IGNORECASE):
        return False, "Rejected AI synthesis falsely claiming available technical indicators are unavailable."

    all_statements = (
        validated_model.key_strengths
        + validated_model.key_concerns
        + validated_model.uncertainties_and_monitoring
    )
    for st in all_statements:
        if registry:
            for eid in st.evidence_ids:
                if eid not in registry:
                    return False, f"Rejected AI synthesis citing nonexistent or non-substantive evidence ID '{eid}'."
        if _INSTITUTIONAL_ACCUMULATION_PATTERN.search(st.text) and "institutional" not in corpus_text_lower:
            return False, "Rejected AI statement inferring ungrounded institutional accumulation."
        if _CASH_FLOW_CLAIM_PATTERN.search(st.text) and not ("metric:operating_cash_flow" in registry or "metric:free_cash_flow" in registry or "cash flow" in corpus_text_lower):
            return False, "Rejected AI statement claiming operating/free cash flow without cash-flow metric support."
        if _STRONG_BALANCE_SHEET_PATTERN.search(st.text) and f_label != "STRONG":
            return False, f"Rejected AI statement claiming 'strong balance sheet' when Fundamental verdict is {f_label or 'NON-STRONG'}."

    # Also apply qualitative hallucination guards across full prose
    if _INSTITUTIONAL_ACCUMULATION_PATTERN.search(combined) and "institutional" not in corpus_text_lower:
        return False, "Rejected AI synthesis inferring institutional accumulation/buying from technical indicators."
    if _CASH_FLOW_CLAIM_PATTERN.search(combined) and not ("metric:operating_cash_flow" in registry or "metric:free_cash_flow" in registry or "cash flow" in corpus_text_lower):
        return False, "Rejected AI synthesis claiming operating/free cash flow without cash-flow metrics in snapshot."
    if _STRONG_BALANCE_SHEET_PATTERN.search(combined) and f_label != "STRONG":
        return False, f"Rejected AI synthesis asserting strong balance sheet while Fundamental verdict is {f_label}."

    for seg_name, seg_pat in _SEGMENT_CLAIM_PATTERNS:
        m = seg_pat.search(combined)
        if m and m.group(0).lower() not in corpus_text_lower:
            return False, f"Rejected AI synthesis making ungrounded segment claim ('{seg_name}') absent from supplied evidence."

    for topic_name, topic_pat in _GENERIC_PRIOR_CLAIMS:
        if topic_pat.search(combined):
            has_keyword = any(tok in corpus_text_lower for tok in topic_name.split())
            if not has_keyword:
                return False, f"Rejected AI synthesis injecting generic ungrounded assumption ('{topic_name}')."

    if s_label == "NEUTRAL" and _SENTIMENT_OPTIMISM_PATTERN.search(combined):
        # Reject unless explicitly citing analyzed article IDs and acknowledging NEUTRAL classification
        if "article:" not in str(raw.get("key_strengths")) and "NEUTRAL" not in validated_model.executive_summary.upper():
            return False, "Rejected AI synthesis contradicting deterministic NEUTRAL sentiment label without article grounding."

    if contracts:
        allowed_nums = _collect_allowed_numbers(contracts)
        for m in _PCT_CLAIM_PATTERN.finditer(combined):
            claimed = float(m.group(1))
            if allowed_nums and min(abs(claimed - a) for a in allowed_nums) > 0.25:
                return False, f"Rejected AI synthesis citing unsupported percentage figure ({claimed}%)."

        for cur_m in _CURRENCY_NUM_PATTERN.finditer(combined):
            raw_num = float(cur_m.group(1).replace(",", ""))
            if allowed_nums and min(abs(raw_num - a) / max(1.0, a) for a in allowed_nums) > 0.02:
                return False, f"Rejected AI synthesis citing unsupported currency figure ({cur_m.group(0)})."

        allowed_urls_joined = " ".join(
            str(r)
            for c in contracts.values()
            if c
            for r in (c.get("evidence_references") or [])
        ).lower()
        for url_m in _URL_CLAIM_PATTERN.finditer(combined):
            claimed_url = url_m.group(0).lower()
            if claimed_url not in allowed_urls_joined:
                return False, f"Rejected AI synthesis citing unverified external URL ({url_m.group(0)})."

    return True, None


def synthesize_supervisor_and_build_report(
    stock_identity: Dict[str, Any],
    analysis_period: str,
    snapshot_capture_time: Optional[str],
    workflow_input_snapshot_id: Optional[str],
    workflow_status: str,
    contracts: Dict[str, Optional[Dict[str, Any]]],
    conflicts: List[Dict[str, Any]],
    agent_statuses: Dict[str, Dict[str, Any]],
    linked_result_ids: Dict[str, Optional[int]],
    methodology_versions: Dict[str, str],
    errors: List[str],
    warnings: List[str],
    use_gemini: bool = True,
    source_provenance: Optional[Dict[str, Any]] = None,
) -> Tuple[Dict[str, Any], bool, Optional[str], List[str]]:
    """
    Runs evidence-grounded Gemini Supervisor synthesis (or deterministic fallback) conditioned solely
    on validated SharedAgentOutputContracts & explicit evidence IDs, validates all claims, and returns
    the complete ConsolidatedResearchReportSchema dictionary.
    """
    extra_warnings: List[str] = []
    evidence_registry, corpus_text_lower, substantive_doc_count = _build_evidence_registry(
        contracts, conflicts, source_provenance=source_provenance
    )
    source_transparency = _build_source_transparency(
        contracts, agent_statuses, source_provenance, evidence_registry
    )
    det_syn = _build_deterministic_supervisor_synthesis(
        stock_identity,
        analysis_period,
        workflow_status,
        contracts,
        conflicts,
        evidence_registry=evidence_registry,
        source_transparency=source_transparency,
    )

    ai_used = False
    model_name = "None"
    chosen_syn = det_syn

    if use_gemini:
        safe_name = sanitize_untrusted_text(stock_identity.get("company_name"), 160)
        f_c0 = contracts.get("FUNDAMENTAL") or {}
        t_c0 = contracts.get("TECHNICAL") or {}
        s_c0 = contracts.get("NEWS_SENTIMENT") or {}
        r_c0 = contracts.get("RISK") or {}

        f_m0 = f_c0.get("calculated_metrics") or {}
        f_cls0 = f_c0.get("deterministic_classification") or {}
        f_cov0 = f_c0.get("data_coverage_and_limitations") or {}
        f_kv = ", ".join(
            f"{k}={_metric_fmt(f_m0, k)}"
            for k in (
                "gross_profit_margin", "operating_margin", "net_profit_margin",
                "roe", "roa", "debt_to_equity", "current_ratio",
                "revenue_growth", "net_income_growth", "pe_ratio", "pb_ratio",
            )
            if f_m0.get(k) is not None
        )
        t_m0 = t_c0.get("calculated_metrics") or {}
        t_cls0 = t_c0.get("deterministic_classification") or {}
        t_cov0 = t_c0.get("data_coverage_and_limitations") or {}
        s_m0 = s_c0.get("calculated_metrics") or {}
        s_cls0 = s_c0.get("deterministic_classification") or {}
        r_m0 = r_c0.get("calculated_metrics") or {}
        r_cls0 = r_c0.get("deterministic_classification") or {}

        evidence_lines: List[str] = [
            f"FUNDAMENTAL status={f_c0.get('execution_status')} verdict={f_cls0.get('label')} score={f_cls0.get('score_100')}/100 period={f_cov0.get('reporting_period')}",
            f"FUNDAMENTAL_RATIOS {f_kv[:310]}",
            (
                f"TECHNICAL status={t_c0.get('execution_status')} bias={t_cls0.get('label')} basis={t_cov0.get('price_basis')} "
                f"sessions={t_cov0.get('records_analyzed')} close={t_m0.get('close')} rsi_14={t_m0.get('rsi_14')} "
                f"sma_20={t_m0.get('sma_20')} sma_50={t_m0.get('sma_50')} sma_200={t_m0.get('sma_200')} macd={t_m0.get('macd')} signal={t_m0.get('macd_signal')}"
            ),
            (
                f"NEWS_SENTIMENT status={s_c0.get('execution_status')} sentiment={s_cls0.get('label')} "
                f"score={s_cls0.get('sentiment_score')} analyzed_articles={s_m0.get('analyzed_articles_count')} recency_days=90"
            ),
            (
                f"RISK status={r_c0.get('execution_status')} risk_level={r_cls0.get('label')} risk_score={r_cls0.get('risk_score')}/100 "
                f"vol_20d_pct={r_m0.get('volatility_20d_pct')}% max_drawdown_pct={r_m0.get('max_drawdown_pct')}% var_95_daily_pct={r_m0.get('var_95_daily_pct')}%"
            ),
            f"DOCUMENTS_SUBSTANTIVE_EXTRACTED_COUNT {substantive_doc_count}",
        ]
        for c_item in conflicts:
            evidence_lines.append(
                f"CONFLICT type={c_item.get('conflict_type')} agents={c_item.get('participating_agents')} {sanitize_untrusted_text(c_item.get('explanation'), 200)}"
            )
        for art in ((source_provenance or {}).get("analyzed_news_inventory") or [])[:8]:
            evidence_lines.append(
                f"NEWS {art.get('evidence_id')} ({art.get('source_name')}): {sanitize_untrusted_text(art.get('headline'), 180)}"
            )
        for k_ag, c_ag in (("FUNDAMENTAL", f_c0), ("TECHNICAL", t_c0), ("NEWS_SENTIMENT", s_c0), ("RISK", r_c0)):
            for lim in ((c_ag.get("data_coverage_and_limitations") or {}).get("limitations") or [])[:2]:
                evidence_lines.append(f"LIMITATION {k_ag}: {sanitize_untrusted_text(lim, 240)}")

        valid_ids_list = sorted(evidence_registry.keys())
        fenced_evidence = wrap_untrusted_evidence(
            evidence_lines,
            label="VALIDATED_SPECIALIST_EVIDENCE",
        )
        example_ids = valid_ids_list[:2] if len(valid_ids_list) >= 2 else valid_ids_list
        prompt = f"""Company: {safe_name} ({sanitize_untrusted_text(stock_identity.get('exchange'), 16)}: {sanitize_untrusted_text(stock_identity.get('ticker'), 24)})
Analysis Period: {analysis_period}
Workflow Completion Status: {workflow_status}
Rule-Based Cross-Agent Conflicts Count: {len(conflicts)}
Substantively Extracted Corporate PDF Filings Count: {substantive_doc_count}

STRICT WHITELIST OF ALLOWED evidence_ids (every evidence_ids array entry MUST be copied character-for-character from this exact list, e.g. {example_ids}; NEVER use JSON keys like 'conflicts' or 'recent_news_headlines'):
{valid_ids_list}

Authoritative Specialist Metrics, Classifications & Headlines (read-only evidence):
{fenced_evidence}

Return strictly valid JSON matching SupervisorSynthesisSchema:
- executive_summary: 90-160 words strictly grounded in the quantitative metrics above. You MUST state actual numeric figures with units and reporting periods directly in prose (e.g., Operating Margin %, Net Margin %, ROE %, D/E x, Current Ratio x, P/E x, P/B x, Close price, RSI-14, Sentiment Score & article count, Risk Score /100, Volatility %, Max Drawdown %) plus the primary data limitation — never merely list metric names without values. Do NOT repeat this paragraph in conclusion_narrative.
- integrated_interpretation: Concise synthesis of multi-horizon interaction across fiscal statements, price action, news headlines, and risk. If Rule-Based Cross-Agent Conflicts Count is 0, explicitly state no rule-based cross-agent conflicts were detected; do NOT invent a divergence.
- divergence_explanation: If conflicts == 0, explain complementary lenses and distinct time horizons without claiming a conflict exists. If conflicts > 0, explain the exact detected conflicts referencing participating agents.
- key_strengths: 1-4 grounded objects {{"text": "...", "evidence_ids": [...]}}. Every entry in evidence_ids MUST come ONLY from the STRICT WHITELIST above. Do NOT claim 'strong balance sheet' unless Fundamental label is STRONG.
- key_concerns: 1-4 grounded objects {{"text": "...", "evidence_ids": [...]}}. Every entry in evidence_ids MUST come ONLY from the STRICT WHITELIST above.
- uncertainties_and_monitoring: 1-4 grounded objects {{"text": "...", "evidence_ids": [...]}}. Every entry in evidence_ids MUST come ONLY from the STRICT WHITELIST above.
- conclusion_narrative: 50-100 words synthesizing takeaways and data gaps without repeating executive_summary verbatim.
CRITICAL GROUNDING RULES:
- Never infer institutional buying/accumulation from technical indicators.
- Never claim operating/free cash flow unless cash flow metrics exist in calculated_metrics.
- Never mention company segments, competition, tariffs, or regulatory watchpoints unless explicitly stated in NEWS lines above.
- Never alter deterministic verdict labels or calculated numbers.
- No BUY/SELL/HOLD recommendations or price targets.
"""
        sys_inst = (
            "You are the Lead Equity Research Supervisor producing strictly evidence-grounded institutional synthesis. "
            "Every qualitative statement must trace directly to valid_evidence_ids supplied in the prompt. "
            "Omit unsupported assumptions or state clearly when evidence is unavailable."
        )
        raw_syn = gemini_service.call_structured_interpretation(
            prompt=prompt,
            system_instruction=sys_inst,
            fallback_data=det_syn,
            response_schema=SupervisorSynthesisSchema,
        )
        valid_ok, reject_reason = _validate_supervisor_synthesis(
            raw_syn,
            contracts=contracts,
            conflicts=conflicts,
            evidence_registry=evidence_registry,
            corpus_text_lower=corpus_text_lower,
        )
        if valid_ok:
            chosen_syn = raw_syn
            ai_used = True
            model_name = str(raw_syn.get("model_name") or "gemini")
        elif reject_reason:
            extra_warnings.append(f"Supervisor synthesis fallback used: {reject_reason}")

    f_c = contracts.get("FUNDAMENTAL") or {}
    t_c = contracts.get("TECHNICAL") or {}
    s_c = contracts.get("NEWS_SENTIMENT") or {}
    r_c = contracts.get("RISK") or {}

    all_sources: List[str] = []
    all_limitations: List[str] = []
    provisional_or_missing: List[str] = []
    fallback_notes: List[str] = []

    for ag_key, c in [("FUNDAMENTAL", f_c), ("TECHNICAL", t_c), ("NEWS_SENTIMENT", s_c), ("RISK", r_c)]:
        for src in (c.get("evidence_references") or []):
            if src and src not in all_sources:
                all_sources.append(str(src))
        cov = c.get("data_coverage_and_limitations") or {}
        for lim in (cov.get("limitations") or []):
            if lim and lim not in all_limitations:
                all_limitations.append(str(lim))
        st_info = agent_statuses.get(ag_key) or {}
        if st_info.get("status") == "FALLBACK" or not c.get("ai_available", False):
            fallback_notes.append(f"{ag_key}: deterministic synthesis applied (AI unavailable/fallback)")
        if st_info.get("status") in ("FAILED", "INSUFFICIENT_DATA"):
            provisional_or_missing.append(f"{ag_key}: {st_info.get('status')} ({c.get('error') or 'incomplete data coverage'})")

    if source_transparency.get("is_synthetic_demo") and source_transparency.get("synthetic_data_disclosure"):
        provisional_or_missing.insert(0, str(source_transparency["synthetic_data_disclosure"]))

    if substantive_doc_count == 0:
        provisional_or_missing.append(
            "Corporate filings: stored documents contain metadata/URLs only without substantively extracted PDF text."
        )

    f_metrics = f_c.get("calculated_metrics") or {}
    roa_m = f_metrics.get("roa") or {}
    if isinstance(roa_m, dict) and roa_m.get("is_provisional"):
        provisional_or_missing.append(f"Fundamental ROA provisional/excluded: {roa_m.get('unavailable_reason') or roa_m.get('formatted')}")
    pb_m = f_metrics.get("pb_ratio") or {}
    if isinstance(pb_m, dict) and pb_m.get("uses_older_bvps_fallback"):
        provisional_or_missing.append(f"Fundamental P/B uses prior BVPS period {pb_m.get('period_end')}")

    if errors:
        provisional_or_missing.extend(errors)

    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    if substantive_doc_count > 0:
        disclaimer_txt = (
            "Consolidated multi-agent research synthesis grounded in structured financial metrics, EOD market prices, "
            "substantively extracted corporate filing excerpts, and analyzed public news records. Does not constitute BUY/SELL/HOLD investment advice."
        )
    else:
        disclaimer_txt = (
            "Consolidated multi-agent research synthesis grounded in structured financial statement metrics, historical EOD market prices, "
            "stored public document metadata, and analyzed news headlines/excerpts (full corporate PDF text extraction unavailable). "
            "Does not constitute BUY/SELL/HOLD investment advice or price target predictions."
        )
    if source_transparency.get("is_synthetic_demo"):
        disclaimer_txt += (
            " Underlying dataset includes clearly labelled synthetic demonstration fixtures "
            "(synthetic_demo_fixture / [Synthetic Demo]) generated with external providers disabled."
        )

    report_model = ConsolidatedResearchReportSchema(
        company_and_context={
            "company_name": stock_identity.get("company_name"),
            "ticker": stock_identity.get("ticker"),
            "exchange": stock_identity.get("exchange"),
            "sector": stock_identity.get("sector"),
            "latest_market_price": (
                stock_identity.get("latest_market_price")
                if stock_identity.get("latest_market_price") is not None
                else stock_identity.get("latest_price")
            ),
            "latest_price_date": stock_identity.get("latest_price_date"),
            "analysis_period": analysis_period,
            "snapshot_capture_time": snapshot_capture_time,
            "workflow_input_snapshot_id": workflow_input_snapshot_id,
            "research_completion_status": workflow_status,
            "report_generated_at": now_iso,
        },
        executive_summary={
            "narrative": chosen_syn["executive_summary"],
            "integrated_interpretation": chosen_syn["integrated_interpretation"],
            "ai_available": ai_used,
            "model_name": model_name,
            "analysis_mode": "GEMINI_SUPERVISOR_SYNTHESIS" if ai_used else "DETERMINISTIC_SUPERVISOR_SYNTHESIS",
        },
        fundamental_analysis={
            "execution_status": (f_c.get("execution_status") or agent_statuses.get("FUNDAMENTAL", {}).get("status", "FAILED")),
            "verdict": (f_c.get("deterministic_classification") or {}).get("label"),
            "score_100": (f_c.get("deterministic_classification") or {}).get("score_100"),
            "reporting_period": (f_c.get("data_coverage_and_limitations") or {}).get("reporting_period"),
            "calculation_details": (f_c.get("data_coverage_and_limitations") or {}).get("calculation_details") or {},
            "key_ratios": f_metrics,
            "ai_summary": (f_c.get("ai_interpretation") or {}).get("summary"),
            "persisted_result_id": linked_result_ids.get("FUNDAMENTAL"),
            "methodology_version": methodology_versions.get("FUNDAMENTAL"),
        },
        technical_analysis={
            "execution_status": (t_c.get("execution_status") or agent_statuses.get("TECHNICAL", {}).get("status", "FAILED")),
            "bias": (t_c.get("deterministic_classification") or {}).get("label"),
            "price_basis": (t_c.get("data_coverage_and_limitations") or {}).get("price_basis"),
            "records_analyzed": (t_c.get("data_coverage_and_limitations") or {}).get("records_analyzed"),
            "indicators": t_c.get("calculated_metrics") or {},
            "conditions": (t_c.get("deterministic_classification") or {}).get("conditions") or {},
            "ai_summary": (t_c.get("ai_interpretation") or {}).get("summary"),
            "persisted_result_id": linked_result_ids.get("TECHNICAL"),
            "methodology_version": methodology_versions.get("TECHNICAL"),
        },
        news_and_sentiment_analysis={
            "execution_status": (s_c.get("execution_status") or agent_statuses.get("NEWS_SENTIMENT", {}).get("status", "FAILED")),
            "overall_sentiment": (s_c.get("deterministic_classification") or {}).get("label"),
            "sentiment_score": (s_c.get("deterministic_classification") or {}).get("sentiment_score"),
            "metrics": s_c.get("calculated_metrics") or {},
            "key_corporate_events": (s_c.get("ai_interpretation") or {}).get("key_corporate_events") or [],
            "ai_summary": (s_c.get("ai_interpretation") or {}).get("summary"),
            "grounded_references": s_c.get("evidence_references") or [],
            "persisted_result_id": linked_result_ids.get("NEWS_SENTIMENT"),
            "methodology_version": methodology_versions.get("NEWS_SENTIMENT"),
        },
        risk_assessment={
            "execution_status": (r_c.get("execution_status") or agent_statuses.get("RISK", {}).get("status", "FAILED")),
            "risk_level": (r_c.get("deterministic_classification") or {}).get("label"),
            "risk_score": (r_c.get("deterministic_classification") or {}).get("risk_score"),
            "overall_recommendation": (r_c.get("deterministic_classification") or {}).get("overall_recommendation"),
            "quantitative_metrics": r_c.get("calculated_metrics") or {},
            "ai_summary": (r_c.get("ai_interpretation") or {}).get("summary"),
            "limitations": (r_c.get("data_coverage_and_limitations") or {}).get("limitations") or [],
            "persisted_result_id": linked_result_ids.get("RISK"),
            "methodology_version": methodology_versions.get("RISK"),
        },
        cross_agent_findings={
            "conflicts_count": len(conflicts),
            "conflicts": conflicts,
            "divergence_explanation": chosen_syn["divergence_explanation"],
        },
        research_conclusion={
            "key_strengths": chosen_syn["key_strengths"],
            "key_concerns": chosen_syn["key_concerns"],
            "uncertainties_and_monitoring": chosen_syn["uncertainties_and_monitoring"],
            "narrative": chosen_syn["conclusion_narrative"],
            "advisory_disclaimer": disclaimer_txt,
        },
        evidence_and_limitations={
            "source_references": all_sources,
            "source_transparency": source_transparency,
            "evidence_registry": evidence_registry,
            "provisional_or_missing_disclosures": provisional_or_missing,
            "ai_fallback_disclosures": fallback_notes,
            "methodological_limitations": all_limitations,
            "warnings": [*warnings, *extra_warnings],
            "methodology_versions": methodology_versions,
        },
    )
    return report_model.model_dump(), ai_used, model_name, extra_warnings
