"""Deterministic historical comparison between two persisted consolidated research reports."""

import datetime
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from backend.app.db import models
from backend.app.services.orchestration.workflow_persistence import list_workflows_for_user


class WorkflowComparisonNotFoundError(Exception):
    """Raised when one or both requested workflows do not exist."""


class UnauthorizedComparisonError(PermissionError):
    """Raised when caller is not authorized to view one of the workflows."""


class InvalidComparisonError(ValueError):
    """Raised when workflows cannot be compared (e.g., same ID or different companies)."""


class UnreadyComparisonReportError(Exception):
    """Raised when a workflow does not have a valid persisted consolidated report."""


def _as_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, dict):
        return _as_float(val.get("value"))
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def _metric_info(mapping: Optional[Dict[str, Any]], key: str) -> Tuple[Optional[float], Optional[str], bool, Optional[str]]:
    """Extracts (numeric_value, formatted_str, is_provisional, unavailable_reason)."""
    if not isinstance(mapping, dict):
        return None, None, False, None
    raw = mapping.get(key)
    if raw is None:
        return None, None, False, None
    if isinstance(raw, dict):
        num = _as_float(raw.get("value"))
        fmt = raw.get("formatted")
        prov = bool(raw.get("is_provisional", False) or raw.get("uses_older_bvps_fallback", False))
        reason = raw.get("unavailable_reason")
        return num, (str(fmt) if fmt is not None else None), prov, reason
    num = _as_float(raw)
    return num, (f"{num}" if num is not None else None), False, None


def _evaluate_direction(metric_key: str, rule: str, prev_val: Optional[float], next_val: Optional[float]) -> str:
    """
    Returns semantic change tone: 'POSITIVE' (favorable change), 'NEGATIVE' (unfavorable change),
    'NEUTRAL' (informational change or unchanged), or 'NOT_APPLICABLE'.
    Avoids treating every numeric increase as positive (e.g., volatility/leverage up is unfavorable).
    """
    if prev_val is None or next_val is None:
        return "NOT_APPLICABLE"
    diff = next_val - prev_val
    if abs(diff) < 1e-9:
        return "NEUTRAL"

    if rule == "FAVORABLE_UP":
        return "POSITIVE" if diff > 0 else "NEGATIVE"
    if rule == "FAVORABLE_DOWN":
        return "POSITIVE" if diff < 0 else "NEGATIVE"
    if rule == "FAVORABLE_SMALLER_MAGNITUDE":
        # Used for drawdown/VaR where -18% -> -12% (smaller magnitude) means lower historical loss tail
        prev_mag = abs(prev_val)
        next_mag = abs(next_val)
        if abs(next_mag - prev_mag) < 1e-9:
            return "NEUTRAL"
        return "POSITIVE" if next_mag < prev_mag else "NEGATIVE"
    return "NEUTRAL"


_COMPARED_METRIC_SPECS: List[Dict[str, Any]] = [
    # Fundamental Ratios & Score
    {"section": "FUNDAMENTAL", "key": "revenue_growth", "label": "Revenue Growth", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "revenue_growth")},
    {"section": "FUNDAMENTAL", "key": "net_income_growth", "label": "Net Income Growth", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "net_income_growth")},
    {"section": "FUNDAMENTAL", "key": "gross_profit_margin", "label": "Gross Margin", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "gross_profit_margin")},
    {"section": "FUNDAMENTAL", "key": "operating_margin", "label": "Operating Margin", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "operating_margin")},
    {"section": "FUNDAMENTAL", "key": "net_profit_margin", "label": "Net Profit Margin", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "net_profit_margin")},
    {"section": "FUNDAMENTAL", "key": "roe", "label": "Return on Equity (ROE)", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "roe")},
    {"section": "FUNDAMENTAL", "key": "roa", "label": "Return on Assets (ROA)", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "roa")},
    {"section": "FUNDAMENTAL", "key": "debt_to_equity", "label": "Debt-to-Equity", "unit_kind": "ABSOLUTE", "rule": "FAVORABLE_DOWN", "source_path": ("fundamental_analysis", "key_ratios", "debt_to_equity")},
    {"section": "FUNDAMENTAL", "key": "current_ratio", "label": "Current Ratio", "unit_kind": "ABSOLUTE", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "key_ratios", "current_ratio")},
    {"section": "FUNDAMENTAL", "key": "pe_ratio", "label": "P/E Multiple", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("fundamental_analysis", "key_ratios", "pe_ratio")},
    {"section": "FUNDAMENTAL", "key": "pb_ratio", "label": "P/B Multiple", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("fundamental_analysis", "key_ratios", "pb_ratio")},
    {"section": "FUNDAMENTAL", "key": "fundamental_score", "label": "Fundamental Score (0-100)", "unit_kind": "ABSOLUTE", "rule": "FAVORABLE_UP", "source_path": ("fundamental_analysis", "score_100")},

    # Technical Indicators
    {"section": "TECHNICAL", "key": "close", "label": "Snapshot Close Price", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("technical_analysis", "indicators", "close")},
    {"section": "TECHNICAL", "key": "rsi_14", "label": "RSI (14)", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("technical_analysis", "indicators", "rsi_14")},
    {"section": "TECHNICAL", "key": "macd", "label": "MACD", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("technical_analysis", "indicators", "macd")},
    {"section": "TECHNICAL", "key": "sma_50", "label": "SMA (50)", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("technical_analysis", "indicators", "sma_50")},
    {"section": "TECHNICAL", "key": "sma_200", "label": "SMA (200)", "unit_kind": "ABSOLUTE", "rule": "NEUTRAL", "source_path": ("technical_analysis", "indicators", "sma_200")},

    # News & Sentiment
    {"section": "NEWS_SENTIMENT", "key": "sentiment_score", "label": "Sentiment Score (-1 to +1)", "unit_kind": "ABSOLUTE", "precision": 4, "rule": "NEUTRAL", "source_path": ("news_and_sentiment_analysis", "sentiment_score")},
    {"section": "NEWS_SENTIMENT", "key": "analyzed_articles_count", "label": "Analyzed News Articles", "unit_kind": "ABSOLUTE", "precision": 0, "rule": "NEUTRAL", "source_path": ("news_and_sentiment_analysis", "metrics", "analyzed_articles_count")},

    # Risk Assessment
    {"section": "RISK", "key": "risk_score", "label": "Composite Risk Score (0-100)", "unit_kind": "ABSOLUTE", "rule": "FAVORABLE_DOWN", "source_path": ("risk_assessment", "risk_score")},
    {"section": "RISK", "key": "volatility_20d_pct", "label": "Annualized Volatility", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_DOWN", "source_path": ("risk_assessment", "quantitative_metrics", "volatility_20d_pct")},
    {"section": "RISK", "key": "max_drawdown_pct", "label": "Maximum Historical Drawdown", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_SMALLER_MAGNITUDE", "source_path": ("risk_assessment", "quantitative_metrics", "max_drawdown_pct")},
    {"section": "RISK", "key": "var_95_daily_pct", "label": "95% Daily Historical VaR", "unit_kind": "PERCENT_POINTS", "rule": "FAVORABLE_SMALLER_MAGNITUDE", "source_path": ("risk_assessment", "quantitative_metrics", "var_95_daily_pct")},
]


def _extract_by_path(rep: Dict[str, Any], path: Tuple[str, ...]) -> Tuple[Optional[float], Optional[str], bool, Optional[str]]:
    curr: Any = rep
    for i, part in enumerate(path):
        if not isinstance(curr, dict):
            return None, None, False, None
        if i == len(path) - 1:
            return _metric_info(curr, part)
        curr = curr.get(part)
    return None, None, False, None


def _extract_wf_metadata(wf: models.WorkflowExecution, rep: Dict[str, Any]) -> Dict[str, Any]:
    ctx = rep.get("company_and_context") or {}
    fa = rep.get("fundamental_analysis") or {}
    ta = rep.get("technical_analysis") or {}
    na = rep.get("news_and_sentiment_analysis") or {}
    ra = rep.get("risk_assessment") or {}
    ev = rep.get("evidence_and_limitations") or {}
    src_tr = ev.get("source_transparency") or {}

    return {
        "workflow_id": wf.workflow_id,
        "execution_status": wf.execution_status,
        "analysis_period": wf.analysis_period,
        "workflow_input_snapshot_id": wf.workflow_input_snapshot_id or ctx.get("workflow_input_snapshot_id"),
        "report_generated_at": (
            wf.report_generated_at.isoformat()
            if wf.report_generated_at
            else ctx.get("report_generated_at") or (wf.created_at.isoformat() if wf.created_at else None)
        ),
        "latest_market_price": ctx.get("latest_market_price"),
        "latest_price_date": ctx.get("latest_price_date"),
        "reporting_period": fa.get("reporting_period"),
        "financial_scope": (fa.get("calculation_details") or {}).get("statement_scope"),
        "price_basis": ta.get("price_basis"),
        "records_analyzed": ta.get("records_analyzed"),
        "substantive_documents_count": (src_tr.get("corporate_documents") or {}).get("substantive_extracted_count"),
        "methodology_versions": ev.get("methodology_versions") or wf.methodology_versions or {},
        "report_schema_version": rep.get("report_schema_version") or wf.report_schema_version or "1.0",
        "classifications": {
            "FUNDAMENTAL": fa.get("verdict") or "UNAVAILABLE",
            "TECHNICAL": ta.get("bias") or "UNAVAILABLE",
            "NEWS_SENTIMENT": na.get("overall_sentiment") or "UNAVAILABLE",
            "RISK": ra.get("risk_level") or "UNAVAILABLE",
        },
        "conflicts_count": len((rep.get("cross_agent_findings") or {}).get("conflicts") or []),
    }


def compare_persisted_reports(
    db: Session,
    user: models.User,
    previous_workflow_id: str,
    next_workflow_id: str,
) -> Dict[str, Any]:
    """
    Deterministically compares two persisted consolidated research workflows for the SAME company.
    Zero LLM calls, zero side effects, zero synthetic defaults for missing numbers.
    """
    prev_id = (previous_workflow_id or "").strip()
    next_id = (next_workflow_id or "").strip()
    if not prev_id or not next_id:
        raise InvalidComparisonError("Both previous_workflow_id and next_workflow_id are required.")
    if prev_id == next_id:
        raise InvalidComparisonError("Select two distinct persisted research workflows to compare.")

    wf_prev = (
        db.query(models.WorkflowExecution)
        .filter(models.WorkflowExecution.workflow_id == prev_id)
        .first()
    )
    if not wf_prev:
        raise WorkflowComparisonNotFoundError(f"Previous workflow '{prev_id}' not found.")

    wf_next = (
        db.query(models.WorkflowExecution)
        .filter(models.WorkflowExecution.workflow_id == next_id)
        .first()
    )
    if not wf_next:
        raise WorkflowComparisonNotFoundError(f"Subsequent workflow '{next_id}' not found.")

    is_admin = (user.role or "").upper() == "ADMIN"
    if (wf_prev.user_id != user.id or wf_next.user_id != user.id) and not is_admin:
        raise UnauthorizedComparisonError("Access denied to one or both referenced research reports.")

    if wf_prev.stock_id != wf_next.stock_id:
        raise InvalidComparisonError(
            "Both reports must belong to the same company. Cross-company historical delta comparison is not supported on this endpoint."
        )

    for label, wf_obj in (("previous", wf_prev), ("next", wf_next)):
        if (
            not wf_obj.is_report_persisted
            or wf_obj.execution_status not in ("COMPLETED", "PARTIAL")
            or not isinstance(wf_obj.consolidated_report, dict)
        ):
            raise UnreadyComparisonReportError(
                f"The {label} workflow '{wf_obj.workflow_id}' does not have a persisted completed/partial report."
            )

    stock = db.query(models.Stock).filter(models.Stock.id == wf_prev.stock_id).first()
    rep_prev: Dict[str, Any] = wf_prev.consolidated_report or {}
    rep_next: Dict[str, Any] = wf_next.consolidated_report or {}

    meta_prev = _extract_wf_metadata(wf_prev, rep_prev)
    meta_next = _extract_wf_metadata(wf_next, rep_next)

    # Compatibility gates
    compatibility_warnings: List[Dict[str, Any]] = []
    is_fully_compatible = True

    if wf_prev.analysis_period != wf_next.analysis_period:
        is_fully_compatible = False
        compatibility_warnings.append({
            "code": "ANALYSIS_PERIOD_MISMATCH",
            "severity": "WARNING",
            "message": f"Analysis horizons differ ({wf_prev.analysis_period} vs {wf_next.analysis_period}); technical indicators, drawdown, VaR, and volatility are not like-for-like.",
        })

    if meta_prev.get("reporting_period") != meta_next.get("reporting_period"):
        compatibility_warnings.append({
            "code": "REPORTING_PERIOD_SHIFT",
            "severity": "INFO",
            "message": f"Fundamental reporting periods differ ('{meta_prev.get('reporting_period') or 'N/A'}' vs '{meta_next.get('reporting_period') or 'N/A'}').",
        })

    if meta_prev.get("financial_scope") and meta_next.get("financial_scope") and meta_prev["financial_scope"] != meta_next["financial_scope"]:
        is_fully_compatible = False
        compatibility_warnings.append({
            "code": "ACCOUNTING_SCOPE_MISMATCH",
            "severity": "WARNING",
            "message": f"Accounting statement scope changed from {meta_prev['financial_scope']} to {meta_next['financial_scope']}; ratios may reflect consolidated vs standalone scope shifts.",
        })

    mv_prev = meta_prev.get("methodology_versions") or {}
    mv_next = meta_next.get("methodology_versions") or {}
    changed_meth = [
        f"{k}: {mv_prev.get(k) or 'N/A'} -> {mv_next.get(k) or 'N/A'}"
        for k in sorted(set(mv_prev.keys()) | set(mv_next.keys()))
        if mv_prev.get(k) != mv_next.get(k)
    ]
    changed_meth_modules = {
        k for k in (set(mv_prev.keys()) | set(mv_next.keys()))
        if mv_prev.get(k) != mv_next.get(k)
    }
    if changed_meth:
        is_fully_compatible = False
        compatibility_warnings.append({
            "code": "METHODOLOGY_VERSION_CHANGED",
            "severity": "WARNING",
            "message": f"Methodology version changed between reports ({'; '.join(changed_meth)}); affected module deltas are blocked to avoid misleading cross-version comparisons.",
        })

    scope_mismatch = bool(
        meta_prev.get("financial_scope")
        and meta_next.get("financial_scope")
        and meta_prev["financial_scope"] != meta_next["financial_scope"]
    )
    period_mismatch = wf_prev.analysis_period != wf_next.analysis_period
    price_basis_mismatch = bool(
        meta_prev.get("price_basis")
        and meta_next.get("price_basis")
        and meta_prev["price_basis"] != meta_next["price_basis"]
    )

    if price_basis_mismatch:
        is_fully_compatible = False
        compatibility_warnings.append({
            "code": "PRICE_BASIS_MISMATCH",
            "severity": "WARNING",
            "message": f"Technical price basis differs ({meta_prev['price_basis']} vs {meta_next['price_basis']}); price-based indicator deltas are blocked.",
        })

    if meta_prev.get("execution_status") == "PARTIAL" or meta_next.get("execution_status") == "PARTIAL":
        compatibility_warnings.append({
            "code": "PARTIAL_WORKFLOW_DATA",
            "severity": "WARNING",
            "message": "One or both reports completed in PARTIAL mode with incomplete specialist module coverage.",
        })

    chronological_ok: Optional[bool] = None
    t1 = wf_prev.report_generated_at or wf_prev.created_at
    t2 = wf_next.report_generated_at or wf_next.created_at
    if t1 and t2:
        chronological_ok = t2 >= t1
        if not chronological_ok:
            compatibility_warnings.append({
                "code": "REVERSE_CHRONOLOGICAL_ORDER",
                "severity": "INFO",
                "message": "Selected baseline report is timestamped later than the subsequent report; deltas still measure (next - previous).",
            })

    # Metric comparisons
    metric_comparisons: List[Dict[str, Any]] = []
    newly_available_metrics: List[str] = []
    no_longer_available_metrics: List[str] = []
    material_changes: List[str] = []

    for spec in _COMPARED_METRIC_SPECS:
        p_val, p_fmt, p_prov, p_reason = _extract_by_path(rep_prev, spec["source_path"])
        n_val, n_fmt, n_prov, n_reason = _extract_by_path(rep_next, spec["source_path"])

        block_reasons: List[str] = []
        sec = spec["section"]
        if sec in changed_meth_modules:
            block_reasons.append(f"{sec} methodology version changed")
        if scope_mismatch and sec == "FUNDAMENTAL":
            block_reasons.append("accounting statement scope differs (consolidated vs standalone)")
        if price_basis_mismatch and (sec in ("TECHNICAL", "RISK")):
            block_reasons.append("price adjustment basis differs")
        if period_mismatch and sec in ("TECHNICAL", "RISK") and spec["key"] != "close":
            block_reasons.append(f"analysis horizon differs ({wf_prev.analysis_period} vs {wf_next.analysis_period})")

        if block_reasons:
            avail_status = "INCOMPATIBLE_BLOCKED"
        elif p_val is not None and n_val is not None:
            avail_status = "AVAILABLE_BOTH"
        elif p_val is None and n_val is not None:
            avail_status = "NEWLY_AVAILABLE"
            newly_available_metrics.append(spec["label"])
        elif p_val is not None and n_val is None:
            avail_status = "NO_LONGER_AVAILABLE"
            no_longer_available_metrics.append(spec["label"])
        else:
            avail_status = "UNAVAILABLE_BOTH"

        prec = spec.get("precision", 2)
        delta_abs: Optional[float] = None
        delta_formatted: str = "Not Comparable"
        if not block_reasons and p_val is not None and n_val is not None:
            delta_abs = round(n_val - p_val, prec)
            sign = "+" if delta_abs > 0 else ""
            if spec["unit_kind"] == "PERCENT_POINTS":
                delta_formatted = f"{sign}{delta_abs:.2f} pp"
            elif prec == 0:
                delta_formatted = f"{sign}{int(delta_abs)}"
            else:
                delta_formatted = f"{sign}{delta_abs:.{prec}f}"

        direction_tone = (
            "NOT_APPLICABLE"
            if block_reasons
            else _evaluate_direction(spec["key"], spec["rule"], p_val, n_val)
        )
        is_material = False
        if delta_abs is not None:
            if spec["unit_kind"] == "PERCENT_POINTS" and abs(delta_abs) >= 0.5:
                is_material = True
            elif spec["key"] in ("fundamental_score", "risk_score", "rsi_14") and abs(delta_abs) >= 2.0:
                is_material = True
            elif spec["key"] in ("pe_ratio", "pb_ratio", "debt_to_equity", "current_ratio") and abs(delta_abs) >= 0.1:
                is_material = True
            elif spec["key"] == "sentiment_score" and abs(delta_abs) >= 0.05:
                is_material = True

        if is_material and delta_formatted != "Not Comparable":
            material_changes.append(
                f"{spec['label']}: {p_fmt or p_val} -> {n_fmt or n_val} ({delta_formatted})"
            )

        metric_comparisons.append({
            "section": spec["section"],
            "metric_key": spec["key"],
            "label": spec["label"],
            "unit_kind": spec["unit_kind"],
            "previous_value": p_val,
            "previous_formatted": p_fmt or ("Not Available" if p_val is None else f"{p_val:.{prec}f}"),
            "previous_provisional": p_prov,
            "previous_unavailable_reason": p_reason,
            "next_value": n_val,
            "next_formatted": n_fmt or ("Not Available" if n_val is None else f"{n_val:.{prec}f}"),
            "next_provisional": n_prov,
            "next_unavailable_reason": n_reason,
            "delta_value": delta_abs,
            "delta_formatted": delta_formatted,
            "availability_status": avail_status,
            "incompatibility_reason": "; ".join(block_reasons) if block_reasons else None,
            "direction_tone": direction_tone,
            "semantic_rule": spec["rule"],
            "is_material": is_material,
        })

    # Classification transitions
    classification_changes: List[Dict[str, Any]] = []
    for ag_key, ag_label in (
        ("FUNDAMENTAL", "Fundamental Verdict"),
        ("TECHNICAL", "Technical Bias"),
        ("NEWS_SENTIMENT", "News Sentiment"),
        ("RISK", "Risk Level"),
    ):
        prev_cls = meta_prev["classifications"].get(ag_key, "UNAVAILABLE")
        next_cls = meta_next["classifications"].get(ag_key, "UNAVAILABLE")
        changed = prev_cls != next_cls
        classification_changes.append({
            "agent": ag_key,
            "label": ag_label,
            "previous": prev_cls,
            "next": next_cls,
            "changed": changed,
        })
        if changed:
            material_changes.insert(0, f"{ag_label} shifted from {prev_cls} to {next_cls}.")

    # Cross-agent conflict changes
    prev_conflicts = (rep_prev.get("cross_agent_findings") or {}).get("conflicts") or []
    next_conflicts = (rep_next.get("cross_agent_findings") or {}).get("conflicts") or []

    def _conflict_sig(c: Dict[str, Any]) -> str:
        ags = ",".join(sorted(str(x) for x in (c.get("participating_agents") or [])))
        return f"{c.get('conflict_type', 'CONFLICT')}|{ags}"

    prev_sigs = {_conflict_sig(c): c for c in prev_conflicts if isinstance(c, dict)}
    next_sigs = {_conflict_sig(c): c for c in next_conflicts if isinstance(c, dict)}

    added_conflicts = [c for sig, c in next_sigs.items() if sig not in prev_sigs]
    resolved_conflicts = [c for sig, c in prev_sigs.items() if sig not in next_sigs]
    persisting_conflicts = [c for sig, c in next_sigs.items() if sig in prev_sigs]

    return {
        "comparison_mode": "DETERMINISTIC_HISTORICAL_DELTA",
        "stock": {
            "stock_id": wf_prev.stock_id,
            "ticker": stock.ticker if stock else (rep_next.get("company_and_context") or {}).get("ticker"),
            "company_name": stock.name if stock else (rep_next.get("company_and_context") or {}).get("company_name"),
            "exchange": stock.exchange if stock else (rep_next.get("company_and_context") or {}).get("exchange"),
            "currency": (stock.currency if stock and stock.currency else "INR"),
        },
        "previous_report": meta_prev,
        "next_report": meta_next,
        "chronological_order": chronological_ok,
        "compatibility": {
            "is_fully_compatible": is_fully_compatible,
            "warnings": compatibility_warnings,
        },
        "classification_changes": classification_changes,
        "metric_comparisons": metric_comparisons,
        "newly_available_metrics": newly_available_metrics,
        "no_longer_available_metrics": no_longer_available_metrics,
        "cross_agent_conflict_diff": {
            "previous_count": len(prev_conflicts),
            "next_count": len(next_conflicts),
            "added": added_conflicts,
            "resolved": resolved_conflicts,
            "persisting": persisting_conflicts,
        },
        "summary_highlights": material_changes[:12] if material_changes else [
            "No material metric or classification changes exceeded deterministic thresholds between these two snapshots."
        ],
        "analytical_note": (
            "All changes above are deterministic historical snapshot deltas between two persisted reports. "
            "Percentage metrics report percentage-point (pp) changes; scores and multiples report absolute unit deltas. "
            "Causal reasons for fundamental or price movements are not inferred unless directly documented in stored sources."
        ),
    }
