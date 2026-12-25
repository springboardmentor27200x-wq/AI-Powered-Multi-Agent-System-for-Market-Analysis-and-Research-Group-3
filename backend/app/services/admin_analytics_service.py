"""Phase 4 Admin Operational Intelligence, AI/Agent Telemetry, Copilot Analytics & Evaluation Loader."""

import datetime
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.services.db_health_service import run_automated_integrity_checks
from backend.app.services.provider_governance import (
    API_LICENSING_INVENTORY,
    gemini_quota_manager,
)
from backend.app.services.research_persistence_service import METHODOLOGY_VERSIONS

IST_ZONE = ZoneInfo("Asia/Kolkata")
EVAL_BASELINE_PATH = Path(__file__).resolve().parent.parent / "data" / "evaluation_baseline.json"


WINDOW_LABELS: Dict[str, str] = {
    "today": "Today (IST)",
    "7d": "Last 7 Days",
    "30d": "Last 30 Days",
    "all": "All Time",
}


def resolve_ist_window(
    window: Optional[str] = "all",
    now_utc: Optional[datetime.datetime] = None,
) -> Tuple[str, Optional[datetime.datetime], datetime.datetime]:
    """Converts normalized window ('today', '7d', '30d', 'all') into IST-anchored UTC bounds."""
    win = (window or "all").strip().lower()
    if win not in WINDOW_LABELS:
        raise ValueError(f"Unsupported date window '{window}'. Allowed: today, 7d, 30d, all.")
    ref_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=datetime.timezone.utc)

    if win == "all":
        return win, None, ref_utc

    now_ist = ref_utc.astimezone(IST_ZONE)
    if win == "today":
        start_ist = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    elif win == "7d":
        start_ist = (now_ist - datetime.timedelta(days=6)).replace(hour=0, minute=0, second=0, microsecond=0)
    else:
        start_ist = (now_ist - datetime.timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
    return win, start_ist.astimezone(datetime.timezone.utc), ref_utc


def _as_utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
    if not dt:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=datetime.timezone.utc)


def _compute_latency_stats(values: List[int]) -> Dict[str, Any]:
    """Computes real mean/median/P95 over measured samples only. Never fabricates 0 when empty."""
    cleaned = sorted(int(v) for v in values if v is not None and v >= 0)
    n = len(cleaned)
    if n == 0:
        return {
            "sample_count": 0,
            "mean_ms": None,
            "median_ms": None,
            "p95_ms": None,
            "min_ms": None,
            "max_ms": None,
        }
    mean_v = round(sum(cleaned) / n, 1)
    mid = n // 2
    median_v = float(cleaned[mid]) if n % 2 == 1 else round((cleaned[mid - 1] + cleaned[mid]) / 2.0, 1)
    p95_idx = min(n - 1, max(0, int(math.ceil(0.95 * n)) - 1))
    return {
        "sample_count": n,
        "mean_ms": mean_v,
        "median_ms": median_v,
        "p95_ms": float(cleaned[p95_idx]),
        "min_ms": float(cleaned[0]),
        "max_ms": float(cleaned[-1]),
    }


def _ist_day_key(dt: Optional[datetime.datetime]) -> Optional[str]:
    u = _as_utc(dt)
    return u.astimezone(IST_ZONE).strftime("%Y-%m-%d") if u else None


def get_platform_overview_analytics(db: Session, window: str = "all") -> Dict[str, Any]:
    """Section 4: Lifetime DB State vs Selected Window Activity, Daily Trends, Top Companies & User Funnel."""
    win_key, start_utc, end_utc = resolve_ist_window(window)
    now_utc = end_utc

    # A. Current / Lifetime Platform State (Explicitly separated from date-window activity)
    active_sessions = (
        db.query(func.count(models.UserSession.id))
        .filter(models.UserSession.revoked_at.is_(None), models.UserSession.expires_at > now_utc)
        .scalar()
        or 0
    )
    lifetime_state = {
        "registered_users_total": db.query(func.count(models.User.id)).scalar() or 0,
        "active_sessions_current": active_sessions,
        "tracked_equities_total": db.query(func.count(models.Stock.id)).filter(models.Stock.instrument_type == "EQUITY").scalar() or 0,
        "tracked_indices_total": db.query(func.count(models.Stock.id)).filter(models.Stock.instrument_type == "INDEX").scalar() or 0,
        "market_prices_total": db.query(func.count(models.MarketPrice.id)).scalar() or 0,
        "financial_metrics_total": db.query(func.count(models.FinancialMetric.id)).scalar() or 0,
        "financial_documents_total": db.query(func.count(models.FinancialDocument.id)).scalar() or 0,
        "financial_news_total": db.query(func.count(models.FinancialNews.id)).scalar() or 0,
        "watchlist_entries_total": db.query(func.count(models.WatchlistItem.id)).scalar() or 0,
        "pending_demo_requests_current": db.query(func.count(models.DemoRequest.id)).filter(models.DemoRequest.status == "PENDING").scalar() or 0,
        "persisted_reports_total": (
            db.query(func.count(models.WorkflowExecution.id))
            .filter(models.WorkflowExecution.is_report_persisted.is_(True), models.WorkflowExecution.consolidated_report.isnot(None))
            .scalar()
            or 0
        ),
    }

    # B. Activity Metrics Strictly Inside Selected Date Window (Non-interchangeable event definitions)
    user_q = db.query(models.User)
    login_q = db.query(models.LoginHistory)
    search_q = db.query(models.SearchHistory, models.Stock).outerjoin(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
    ws_q = db.query(models.WorkspaceSelectionEvent)
    wf_q = db.query(models.WorkflowExecution, models.Stock).join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
    copilot_q = db.query(models.AssistantMessage).filter(models.AssistantMessage.role == "ASSISTANT")
    demo_q = db.query(models.DemoRequest)

    if start_utc is not None:
        user_q = user_q.filter(models.User.created_at >= start_utc)
        login_q = login_q.filter(models.LoginHistory.attempted_at >= start_utc)
        search_q = search_q.filter(models.SearchHistory.searched_at >= start_utc)
        ws_q = ws_q.filter(models.WorkspaceSelectionEvent.selected_at >= start_utc)
        wf_q = wf_q.filter(models.WorkflowExecution.created_at >= start_utc)
        copilot_q = copilot_q.filter(models.AssistantMessage.created_at >= start_utc)
        demo_q = demo_q.filter(models.DemoRequest.created_at >= start_utc)

    users_window = user_q.all()
    logins_window = login_q.all()
    search_rows = search_q.all()
    ws_rows = ws_q.all()
    wf_rows = wf_q.all()
    copilot_rows = copilot_q.all()
    demos_window = demo_q.count()

    # Deduplicate search actions strictly by (user_id, search_action_id) while marking legacy search_action_id=None
    seen_search_keys = set()
    unique_search_events = 0
    selected_search_events = 0
    legacy_untracked_searches = 0
    searched_stock_counts: Dict[int, Dict[str, Any]] = {}
    search_users: set[int] = set()

    for sh, stk in search_rows:
        if sh.user_id is not None:
            search_users.add(sh.user_id)
        if sh.search_action_id and sh.search_action_id.strip():
            key = ("act", sh.user_id, sh.search_action_id.strip())
            if key in seen_search_keys:
                continue
            seen_search_keys.add(key)
        else:
            legacy_untracked_searches += 1
        unique_search_events += 1
        if sh.status == "SELECTED" and sh.stock_id is not None and stk is not None:
            selected_search_events += 1
            if getattr(stk, "instrument_type", "EQUITY") == "EQUITY":
                entry = searched_stock_counts.setdefault(
                    stk.id,
                    {"stock_id": stk.id, "ticker": stk.ticker, "company_name": stk.name, "search_count": 0},
                )
                entry["search_count"] += 1

    # Workspace switches tracked separately (non-interchangeable with SearchHistory!)
    workspace_switch_count = len(ws_rows)
    for ev in ws_rows:
        if ev.user_id is not None:
            search_users.add(ev.user_id)

    # Deduplicate Copilot turns by (conversation_id, user_id, request_idempotency_key)
    seen_cop_keys = set()
    unique_copilot_requests = 0
    for cm in copilot_rows:
        if cm.request_idempotency_key:
            ck = (cm.conversation_id, cm.user_id, cm.request_idempotency_key)
            if ck in seen_cop_keys:
                continue
            seen_cop_keys.add(ck)
        unique_copilot_requests += 1

    wf_status_dist: Dict[str, int] = defaultdict(int)
    researched_stock_counts: Dict[int, Dict[str, Any]] = {}
    workflow_users: set[int] = set()
    report_users: set[int] = set()
    persisted_in_window = 0

    for wf, stk in wf_rows:
        st_lbl = str(wf.execution_status or "UNKNOWN").upper()
        wf_status_dist[st_lbl] += 1
        if wf.user_id is not None:
            workflow_users.add(wf.user_id)
        if wf.is_report_persisted and wf.consolidated_report is not None:
            persisted_in_window += 1
            if wf.user_id is not None:
                report_users.add(wf.user_id)
        if getattr(stk, "instrument_type", "EQUITY") == "EQUITY":
            rentry = researched_stock_counts.setdefault(
                stk.id,
                {"stock_id": stk.id, "ticker": stk.ticker, "company_name": stk.name, "workflow_count": 0, "persisted_count": 0},
            )
            rentry["workflow_count"] += 1
            if wf.is_report_persisted and wf.consolidated_report is not None:
                rentry["persisted_count"] += 1

    # Daily IST buckets for Registrations vs Search/Selection vs Workflows
    daily_buckets: Dict[str, Dict[str, Any]] = {}

    def _bucket(day_str: Optional[str]) -> Optional[Dict[str, Any]]:
        if not day_str:
            return None
        return daily_buckets.setdefault(
            day_str,
            {"date_ist": day_str, "registrations": 0, "unique_searches": 0, "workflows": 0, "copilot_turns": 0},
        )

    for u in users_window:
        b = _bucket(_ist_day_key(u.created_at))
        if b:
            b["registrations"] += 1
    seen_daily_search = set()
    for sh, _stk in search_rows:
        if sh.search_action_id and sh.search_action_id.strip():
            dk = (sh.user_id, sh.search_action_id.strip())
            if dk in seen_daily_search:
                continue
            seen_daily_search.add(dk)
        b = _bucket(_ist_day_key(sh.searched_at))
        if b:
            b["unique_searches"] += 1
    for wf, _stk in wf_rows:
        b = _bucket(_ist_day_key(wf.created_at))
        if b:
            b["workflows"] += 1
    for cm in copilot_rows:
        b = _bucket(_ist_day_key(cm.created_at))
        if b:
            b["copilot_turns"] += 1

    daily_trends = sorted(daily_buckets.values(), key=lambda x: x["date_ist"])[-30:]

    # Lifetime user cohort funnel (strictly distinct registered users across persisted user-linked tables)
    all_reg_ids = {u.id for u in db.query(models.User.id).all()}
    explored_ids = {
        r[0] for r in db.query(models.SearchHistory.user_id).filter(models.SearchHistory.user_id.isnot(None)).distinct().all()
    } | {
        r[0] for r in db.query(models.WorkspaceSelectionEvent.user_id).filter(models.WorkspaceSelectionEvent.user_id.isnot(None)).distinct().all()
    }
    researched_ids = {
        r[0] for r in db.query(models.WorkflowExecution.user_id).filter(models.WorkflowExecution.user_id.isnot(None)).distinct().all()
    }
    report_ids = {
        r[0]
        for r in db.query(models.WorkflowExecution.user_id)
        .filter(
            models.WorkflowExecution.user_id.isnot(None),
            models.WorkflowExecution.is_report_persisted.is_(True),
            models.WorkflowExecution.consolidated_report.isnot(None),
        )
        .distinct()
        .all()
    }

    reg_cnt = len(all_reg_ids)
    cohort_funnel = [
        {"stage": "Registered Users", "distinct_users": len(all_reg_ids), "pct_of_registered": 100.0 if reg_cnt else None},
        {"stage": "Searched or Selected Company", "distinct_users": len(all_reg_ids & explored_ids), "pct_of_registered": round(len(all_reg_ids & explored_ids) / reg_cnt * 100, 1) if reg_cnt else None},
        {"stage": "Ran Comprehensive Research", "distinct_users": len(all_reg_ids & researched_ids), "pct_of_registered": round(len(all_reg_ids & researched_ids) / reg_cnt * 100, 1) if reg_cnt else None},
        {"stage": "Persisted Research Report", "distinct_users": len(all_reg_ids & report_ids), "pct_of_registered": round(len(all_reg_ids & report_ids) / reg_cnt * 100, 1) if reg_cnt else None},
    ]

    return {
        "window": win_key,
        "window_label": WINDOW_LABELS[win_key],
        "timezone": "Asia/Kolkata",
        "window_start_utc": start_utc.isoformat() if start_utc else None,
        "window_end_utc": end_utc.isoformat(),
        "lifetime_platform_state": lifetime_state,
        "window_activity": {
            "new_registrations": len(users_window),
            "successful_logins": sum(1 for l in logins_window if l.login_status == "SUCCESS"),
            "failed_logins": sum(1 for l in logins_window if l.login_status == "FAILED"),
            "rate_limited_logins": sum(1 for l in logins_window if l.login_status == "RATE_LIMITED"),
            "unique_search_actions": unique_search_events,
            "completed_search_selections": selected_search_events,
            "legacy_untracked_searches": legacy_untracked_searches,
            "workspace_selection_events": workspace_switch_count,
            "comprehensive_workflows_started": len(wf_rows),
            "comprehensive_reports_persisted": persisted_in_window,
            "copilot_unique_requests": unique_copilot_requests,
            "demo_requests_submitted": demos_window,
        },
        "workflow_status_distribution": dict(wf_status_dist),
        "daily_activity_trends": daily_trends,
        "top_searched_equities": sorted(searched_stock_counts.values(), key=lambda x: (-x["search_count"], x["ticker"]))[:5],
        "top_researched_equities": sorted(researched_stock_counts.values(), key=lambda x: (-x["workflow_count"], x["ticker"]))[:5],
        "user_cohort_funnel": cohort_funnel,
    }


def get_agent_and_workflow_analytics(db: Session, window: str = "all") -> Dict[str, Any]:
    """Sections 5–7: Workflow reliability, specialist fresh vs cache hit rates, stage timings & validation telemetry."""
    win_key, start_utc, end_utc = resolve_ist_window(window)

    wf_q = db.query(models.WorkflowExecution, models.Stock).join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
    res_q = db.query(models.AgentResult, models.ResearchTask).outerjoin(models.ResearchTask, models.AgentResult.research_task_id == models.ResearchTask.id)
    if start_utc is not None:
        wf_q = wf_q.filter(models.WorkflowExecution.created_at >= start_utc)
        res_q = res_q.filter(models.AgentResult.created_at >= start_utc)

    wf_rows = wf_q.order_by(desc(models.WorkflowExecution.created_at)).all()
    agent_rows = res_q.all()

    wf_durations: List[int] = []
    status_counts: Dict[str, int] = defaultdict(int)
    ai_assisted_wfs = 0
    deterministic_wfs = 0
    persisted_wfs = 0
    missing_report_wfs = 0
    validation_records: List[Dict[str, Any]] = []
    repair_count = 0
    fallback_count_wf = 0
    stage_durations: Dict[str, List[int]] = defaultdict(list)
    specialist_wf_telemetry: Dict[str, Dict[str, Any]] = {
        k: {
            "agent_name": k,
            "workflow_executions": 0,
            "fresh_compute_count": 0,
            "cache_reuse_count": 0,
            "ai_assisted_count": 0,
            "deterministic_count": 0,
            "fallback_count": 0,
            "failure_count": 0,
            "durations_ms": [],
        }
        for k in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK")
    }

    for wf, stk in wf_rows:
        st = str(wf.execution_status or "UNKNOWN").upper()
        status_counts[st] += 1
        if wf.execution_duration_ms is not None:
            wf_durations.append(int(wf.execution_duration_ms))
        if wf.ai_available:
            ai_assisted_wfs += 1
        else:
            deterministic_wfs += 1
        if wf.is_report_persisted and wf.consolidated_report is not None:
            persisted_wfs += 1
        elif st in ("COMPLETED", "PARTIAL"):
            missing_report_wfs += 1

        node_st = wf.node_statuses or {}
        for nk, nobj in node_st.items():
            if isinstance(nobj, dict) and nobj.get("elapsed_ms") is not None:
                stage_durations[str(nk)].append(int(nobj["elapsed_ms"]))

        ag_st = wf.agent_execution_statuses or {}
        for ak in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"):
            aobj = ag_st.get(ak)
            if not isinstance(aobj, dict):
                continue
            bucket = specialist_wf_telemetry[ak]
            bucket["workflow_executions"] += 1
            if aobj.get("cache_reused") is True:
                bucket["cache_reuse_count"] += 1
            else:
                bucket["fresh_compute_count"] += 1
            if aobj.get("ai_available") is True:
                bucket["ai_assisted_count"] += 1
            else:
                bucket["deterministic_count"] += 1
            ast = str(aobj.get("status") or "").upper()
            if ast == "FALLBACK":
                bucket["fallback_count"] += 1
            if ast == "FAILED":
                bucket["failure_count"] += 1
            if aobj.get("elapsed_ms") is not None:
                bucket["durations_ms"].append(int(aobj["elapsed_ms"]))

        vt = getattr(wf, "validation_telemetry", None)
        if isinstance(vt, dict):
            if vt.get("repair_attempted"):
                repair_count += 1
            if vt.get("fallback_used"):
                fallback_count_wf += 1
            validation_records.append({
                "workflow_id": wf.workflow_id,
                "ticker": stk.ticker,
                "execution_status": st,
                "output_schema_version": vt.get("output_schema_version") or wf.report_schema_version or "1.0",
                "schema_validation_status": vt.get("schema_validation_status") or "Not Recorded",
                "grounding_validation_status": vt.get("grounding_validation_status") or "Not Recorded",
                "repair_attempted": bool(vt.get("repair_attempted")),
                "fallback_used": bool(vt.get("fallback_used")),
                "persistence_status": vt.get("persistence_status") or ("PERSISTED" if wf.is_report_persisted else "NOT_PERSISTED"),
                "recorded_at": wf.created_at.isoformat() if wf.created_at else None,
            })
        else:
            validation_records.append({
                "workflow_id": wf.workflow_id,
                "ticker": stk.ticker,
                "execution_status": st,
                "output_schema_version": wf.report_schema_version or "1.0",
                "schema_validation_status": "Not Recorded (Legacy)",
                "grounding_validation_status": "Not Recorded (Legacy)",
                "repair_attempted": None,
                "fallback_used": None,
                "persistence_status": "PERSISTED" if (wf.is_report_persisted and wf.consolidated_report is not None) else "NOT_PERSISTED",
                "recorded_at": wf.created_at.isoformat() if wf.created_at else None,
            })

    # Persisted AgentResult table summary (standalone + workflow-linked results)
    agent_result_stats: Dict[str, Dict[str, Any]] = {}
    for res, task in agent_rows:
        ak = str(res.agent_name or "UNKNOWN").upper()
        b = agent_result_stats.setdefault(
            ak,
            {
                "agent_name": ak,
                "total_saved_results": 0,
                "standalone_results": 0,
                "workflow_linked_results": 0,
                "ai_assisted_count": 0,
                "deterministic_count": 0,
                "failed_count": 0,
                "durations_ms": [],
                "model_distribution": defaultdict(int),
                "methodology_versions": defaultdict(int),
            },
        )
        b["total_saved_results"] += 1
        if task and task.requested_agents == "COMPREHENSIVE_SUPERVISOR":
            b["workflow_linked_results"] += 1
        else:
            b["standalone_results"] += 1
        if res.ai_available:
            b["ai_assisted_count"] += 1
        else:
            b["deterministic_count"] += 1
        if str(res.status or "").upper() == "FAILED":
            b["failed_count"] += 1
        if res.execution_duration_ms is not None and res.execution_duration_ms >= 0:
            b["durations_ms"].append(int(res.execution_duration_ms))
        m_lbl = res.model_name if (res.model_name and res.model_name != "None") else "Deterministic (No LLM)"
        b["model_distribution"][m_lbl] += 1
        if res.methodology_version:
            b["methodology_versions"][res.methodology_version] += 1

    specialist_summary = []
    for ak in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"):
        wfb = specialist_wf_telemetry[ak]
        arb = agent_result_stats.get(ak, {})
        wf_cnt = wfb["workflow_executions"]
        combined_durations = wfb["durations_ms"] or arb.get("durations_ms", [])
        specialist_summary.append({
            "agent_name": ak,
            "workflow_executions": wf_cnt,
            "fresh_compute_count": wfb["fresh_compute_count"],
            "cache_reuse_count": wfb["cache_reuse_count"],
            "cache_hit_rate_pct": round((wfb["cache_reuse_count"] / wf_cnt) * 100.0, 1) if wf_cnt > 0 else None,
            "saved_agent_results_total": arb.get("total_saved_results", 0),
            "standalone_results": arb.get("standalone_results", 0),
            "workflow_linked_results": arb.get("workflow_linked_results", 0),
            "ai_assisted_count": arb.get("ai_assisted_count", wfb["ai_assisted_count"]),
            "deterministic_count": arb.get("deterministic_count", wfb["deterministic_count"]),
            "fallback_count": wfb["fallback_count"],
            "failure_count": max(wfb["failure_count"], arb.get("failed_count", 0)),
            "latency_stats": _compute_latency_stats(combined_durations),
            "model_distribution": dict(arb.get("model_distribution", {})),
            "active_methodology_version": METHODOLOGY_VERSIONS.get(ak),
        })

    stage_latency_table = [
        {"stage": sk, **_compute_latency_stats(vals)}
        for sk, vals in sorted(stage_durations.items())
    ]

    return {
        "window": win_key,
        "window_label": WINDOW_LABELS[win_key],
        "timezone": "Asia/Kolkata",
        "workflow_summary": {
            "total_workflows": len(wf_rows),
            "status_distribution": dict(status_counts),
            "running_is_not_failure_note": "PENDING and RUNNING workflows represent active background execution and are never classified as FAILED.",
            "persisted_reports_count": persisted_wfs,
            "missing_or_incomplete_reports_count": missing_report_wfs,
            "ai_assisted_workflows": ai_assisted_wfs,
            "deterministic_fallback_workflows": deterministic_wfs,
            "duration_stats": _compute_latency_stats(wf_durations),
            "stage_latency_note": "Wall-clock durations reflect actual measured execution; parallel specialist branch latency should not be summed as actual runtime.",
        },
        "specialist_analytics": specialist_summary,
        "node_stage_latencies": stage_latency_table,
        "validation_and_grounding": {
            "workflows_with_telemetry": sum(1 for r in validation_records if "Not Recorded" not in r["schema_validation_status"]),
            "legacy_uninstrumented_workflows": sum(1 for r in validation_records if "Not Recorded" in r["schema_validation_status"]),
            "repair_attempts_count": repair_count,
            "fallback_applied_count": fallback_count_wf,
            "recent_validation_audit": validation_records[:15],
        },
    }


def get_copilot_analytics(db: Session, window: str = "all") -> Dict[str, Any]:
    """Sections 8–9: Privacy-safe Copilot analytics with deduplicated request counts, latencies & actual tokens."""
    win_key, start_utc, end_utc = resolve_ist_window(window)

    conv_q = db.query(func.count(models.AssistantConversation.id))
    msg_q = db.query(models.AssistantMessage).filter(models.AssistantMessage.role == "ASSISTANT")
    if start_utc is not None:
        conv_q = conv_q.filter(models.AssistantConversation.created_at >= start_utc)
        msg_q = msg_q.filter(models.AssistantMessage.created_at >= start_utc)

    total_convs = conv_q.scalar() or 0
    rows = msg_q.order_by(desc(models.AssistantMessage.created_at)).all()

    seen_logical = set()
    unique_turns: List[models.AssistantMessage] = []
    duplicate_retry_rows = 0
    for m in rows:
        if m.request_idempotency_key:
            dk = (m.conversation_id, m.user_id, m.request_idempotency_key)
            if dk in seen_logical:
                duplicate_retry_rows += 1
                continue
            seen_logical.add(dk)
        unique_turns.append(m)

    status_dist: Dict[str, int] = defaultdict(int)
    intent_dist: Dict[str, int] = defaultdict(int)
    error_cat_dist: Dict[str, int] = defaultdict(int)
    durations: List[int] = []
    fast_path_durations: List[int] = []
    ai_durations: List[int] = []
    stage_buckets: Dict[str, List[int]] = defaultdict(list)

    fast_path_count = 0
    ai_synthesized_count = 0
    prompt_tokens_total = 0
    completion_tokens_total = 0
    total_tokens_total = 0
    token_telemetry_turns = 0
    missing_token_telemetry_turns = 0
    pii_redacted_turns = 0

    for m in unique_turns:
        st = str(m.status or "UNKNOWN").upper()
        status_dist[st] += 1
        intent_dist[str(m.resolved_intent or "UNKNOWN")] += 1
        meta = m.execution_metadata or {}

        if meta.get("error_category"):
            error_cat_dist[str(meta["error_category"])] += 1
        if meta.get("redacted_pii_categories"):
            pii_redacted_turns += 1

        is_fp = bool(meta.get("fast_path_used"))
        if is_fp:
            fast_path_count += 1
        elif meta.get("ai_available"):
            ai_synthesized_count += 1

        dur = meta.get("execution_duration_ms")
        if dur is not None and int(dur) >= 0:
            d_int = int(dur)
            durations.append(d_int)
            if is_fp:
                fast_path_durations.append(d_int)
            elif meta.get("ai_available"):
                ai_durations.append(d_int)

        tb = meta.get("timing_breakdown")
        if isinstance(tb, dict):
            for sk in ("auth_context_ms", "intent_ms", "tool_db_ms", "external_refresh_ms", "gemini_ms", "validation_ms", "persist_ms", "total_ms"):
                if tb.get(sk) is not None and int(tb[sk]) >= 0:
                    stage_buckets[sk].append(int(tb[sk]))

        tu = meta.get("token_usage")
        if isinstance(tu, dict) and any(tu.get(k) is not None for k in ("prompt_tokens", "completion_tokens", "total_tokens")):
            token_telemetry_turns += 1
            prompt_tokens_total += int(tu.get("prompt_tokens") or 0)
            completion_tokens_total += int(tu.get("completion_tokens") or 0)
            total_tokens_total += int(tu.get("total_tokens") or 0)
        else:
            missing_token_telemetry_turns += 1

    stage_breakdown = {
        sk: _compute_latency_stats(vals)
        for sk, vals in sorted(stage_buckets.items())
    }

    return {
        "window": win_key,
        "window_label": WINDOW_LABELS[win_key],
        "timezone": "Asia/Kolkata",
        "privacy_guarantee": "Zero user prompt content, response text, email addresses, or credentials are exposed in Copilot Analytics.",
        "conversations_created": total_convs,
        "unique_logical_requests": len(unique_turns),
        "duplicate_retry_rows_excluded": duplicate_retry_rows,
        "status_distribution": dict(status_dist),
        "fast_path_turns": fast_path_count,
        "ai_synthesized_turns": ai_synthesized_count,
        "fallback_turns": status_dist.get("FALLBACK", 0),
        "failed_turns": status_dist.get("FAILED", 0),
        "unsupported_turns": status_dist.get("UNSUPPORTED", 0),
        "pii_redaction_triggered_turns": pii_redacted_turns,
        "intent_distribution": dict(intent_dist),
        "error_category_distribution": dict(error_cat_dist),
        "overall_latency": _compute_latency_stats(durations),
        "fast_path_latency": _compute_latency_stats(fast_path_durations),
        "ai_path_latency": _compute_latency_stats(ai_durations),
        "stage_timing_breakdown": stage_breakdown,
        "token_usage": {
            "turns_with_recorded_usage": token_telemetry_turns,
            "turns_without_usage_telemetry": missing_token_telemetry_turns,
            "prompt_tokens": prompt_tokens_total if token_telemetry_turns > 0 else None,
            "completion_tokens": completion_tokens_total if token_telemetry_turns > 0 else None,
            "total_tokens": total_tokens_total if token_telemetry_turns > 0 else None,
            "note": "Explicit 0 token usage is recorded only on deterministic zero-LLM fast paths; legacy turns without usage metadata remain uncounted rather than coerced to 0.",
        },
    }


def get_api_governance_summary(db: Session, window: str = "all") -> Dict[str, Any]:
    """Section 10: Data quality checks, per-provider call telemetry, Gemini quota budget & licensing inventory."""
    win_key, start_utc, _end_utc = resolve_ist_window(window)

    log_q = db.query(models.ProviderUsageLog)
    if start_utc is not None:
        log_q = log_q.filter(models.ProviderUsageLog.created_at >= start_utc)
    logs = log_q.order_by(desc(models.ProviderUsageLog.created_at)).all()

    by_provider: Dict[str, Dict[str, Any]] = {}
    for row in logs:
        p = str(row.provider_name or "unknown").lower()
        b = by_provider.setdefault(
            p,
            {
                "provider_name": p,
                "total_calls": 0,
                "success_count": 0,
                "failed_count": 0,
                "rate_limited_count": 0,
                "timeout_count": 0,
                "disabled_count": 0,
                "quota_blocked_count": 0,
                "degraded_count": 0,
                "latencies_ms": [],
                "total_tokens_logged": 0,
                "token_samples": 0,
                "last_event_at": None,
                "last_error_category": None,
            },
        )
        b["total_calls"] += 1
        st = str(row.status or "").upper()
        if st == "SUCCESS":
            b["success_count"] += 1
        elif st == "RATE_LIMITED":
            b["rate_limited_count"] += 1
        elif st == "TIMEOUT":
            b["timeout_count"] += 1
        elif st == "DISABLED":
            b["disabled_count"] += 1
        elif st == "QUOTA_BLOCKED":
            b["quota_blocked_count"] += 1
        elif st == "DEGRADED":
            b["degraded_count"] += 1
        else:
            b["failed_count"] += 1
        if row.latency_ms is not None:
            b["latencies_ms"].append(int(row.latency_ms))
        if row.total_tokens is not None:
            b["token_samples"] += 1
            b["total_tokens_logged"] += int(row.total_tokens)
        if b["last_event_at"] is None and row.created_at:
            b["last_event_at"] = row.created_at.isoformat()
        if b["last_error_category"] is None and row.error_category:
            b["last_error_category"] = row.error_category

    provider_telemetry = []
    for pkey in ("gemini", "yfinance", "google_news_rss", "ir_documents"):
        raw = by_provider.get(pkey)
        if not raw:
            provider_telemetry.append({
                "provider_name": pkey,
                "total_calls": 0,
                "success_count": 0,
                "failed_count": 0,
                "rate_limited_count": 0,
                "timeout_count": 0,
                "disabled_count": 0,
                "quota_blocked_count": 0,
                "degraded_count": 0,
                "latency_stats": _compute_latency_stats([]),
                "total_tokens_logged": None,
                "last_event_at": None,
                "last_error_category": None,
            })
        else:
            provider_telemetry.append({
                **{k: v for k, v in raw.items() if k not in ("latencies_ms", "token_samples")},
                "latency_stats": _compute_latency_stats(raw["latencies_ms"]),
                "total_tokens_logged": raw["total_tokens_logged"] if raw["token_samples"] > 0 else None,
            })

    return {
        "window": win_key,
        "window_label": WINDOW_LABELS[win_key],
        "timezone": "Asia/Kolkata",
        "runtime_controls": {
            "gemini_enabled": bool(settings.GEMINI_ENABLED),
            "gemini_api_configured": bool(settings.GEMINI_API_KEY),
            "market_data_provider_enabled": bool(settings.MARKET_DATA_PROVIDER_ENABLED),
            "news_provider_enabled": bool(settings.NEWS_PROVIDER_ENABLED),
            "document_scraper_enabled": bool(settings.DOCUMENT_SCRAPER_ENABLED),
            "scheduler_enabled": bool(settings.SCHEDULER_ENABLED),
            "public_registration_enabled": bool(settings.PUBLIC_REGISTRATION_ENABLED and not settings.ACADEMIC_DEMO_MODE),
            "academic_demo_mode": bool(settings.ACADEMIC_DEMO_MODE),
        },
        "gemini_quota_state": gemini_quota_manager.get_snapshot(),
        "provider_telemetry": provider_telemetry,
        "licensing_inventory": API_LICENSING_INVENTORY,
        "integrity_checks": run_automated_integrity_checks(db),
    }


def get_system_evaluation_summary() -> Dict[str, Any]:
    """Loads reproducible JSON evaluation baseline (independent of Markdown reports)."""
    if not EVAL_BASELINE_PATH.is_file():
        return {
            "status": "NOT_MEASURED",
            "message": "System evaluation suite has not yet generated evaluation_baseline.json.",
            "financial_evaluation": None,
            "technical_evaluation": None,
            "risk_evaluation": None,
            "workflow_reliability": None,
            "ai_grounding_scenarios": None,
            "copilot_benchmark": None,
        }
    try:
        data = json.loads(EVAL_BASELINE_PATH.read_text(encoding="utf-8"))
        return {
            "status": "MEASURED",
            **data,
        }
    except Exception as exc:
        return {
            "status": "ERROR",
            "message": f"Failed reading evaluation baseline artifact: {type(exc).__name__}",
        }
