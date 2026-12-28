"""LangGraph execution nodes for EquityLens multi-agent research workflow."""

import datetime
import inspect
import time
import uuid
from typing import Any, Dict, List, Optional

from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.data_service import data_service
from backend.app.services.provider_governance import gemini_user_id_scope
from backend.app.services.orchestration.report_synthesis import (
    ConsolidatedResearchReportSchema,
    detect_cross_agent_conflicts,
    synthesize_supervisor_and_build_report,
)
from backend.app.services.orchestration.state import (
    WorkflowState,
    get_workflow_snapshot,
    register_workflow_snapshot,
    release_workflow_snapshot,
)
from backend.app.services.orchestration.workflow_persistence import (
    REPORT_SCHEMA_VERSION,
    SUPERVISOR_METHODOLOGY_VERSION,
    merge_workflow_progress,
)
from backend.app.services.research_persistence_service import (
    METHODOLOGY_VERSIONS,
    normalize_analysis_period,
    research_persistence_service,
)

WORKFLOW_DEADLINE_SECONDS = 180.0


def _now_iso() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _node_meta(
    status: str,
    detail: Optional[str] = None,
    started_at: Optional[str] = None,
    completed_at: Optional[str] = None,
    elapsed_ms: Optional[int] = None,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {
        "status": status,
        "updated_at": completed_at or _now_iso(),
    }
    if started_at:
        meta["started_at"] = started_at
    if completed_at:
        meta["completed_at"] = completed_at
    if elapsed_ms is not None:
        meta["elapsed_ms"] = elapsed_ms
    if detail:
        meta["detail"] = detail
    return meta


def _build_failure_contract(
    agent_name: str,
    stock_identity: Dict[str, Any],
    analysis_period: str,
    snapshot_id: Optional[str],
    meth_ver: str,
    error_msg: str,
) -> Dict[str, Any]:
    return {
        "contract_version": "1.0",
        "agent_name": agent_name,
        "stock": dict(stock_identity or {}),
        "analysis_period": analysis_period,
        "input_snapshot_id": snapshot_id,
        "methodology_version": meth_ver,
        "calculated_metrics": {},
        "deterministic_classification": {"label": "FAILED", "authority": "DETERMINISTIC_PYTHON"},
        "ai_interpretation": {},
        "evidence_references": [],
        "data_coverage_and_limitations": {"limitations": [error_msg]},
        "execution_status": "FAILED",
        "ai_available": False,
        "error": error_msg,
    }


def initialize_workflow_node(state: WorkflowState) -> Dict[str, Any]:
    wf_id = state["workflow_id"]
    now_iso = _now_iso()
    meth_map = {
        **METHODOLOGY_VERSIONS,
        "SUPERVISOR": SUPERVISOR_METHODOLOGY_VERSION,
        "REPORT_SCHEMA": REPORT_SCHEMA_VERSION,
    }
    deadline = float(state.get("deadline_epoch") or (time.monotonic() + WORKFLOW_DEADLINE_SECONDS))
    node_upd = {"initialize_workflow": _node_meta("COMPLETED", started_at=now_iso, completed_at=now_iso, elapsed_ms=0)}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        execution_status="RUNNING",
        methodology_versions=meth_map,
    )
    return {
        "workflow_status": "RUNNING",
        "deadline_epoch": deadline,
        "methodology_versions": meth_map,
        "synthesis_repair_attempts": 0,
        "route_reason": None,
        "node_statuses": node_upd,
        "execution_timestamps": {"workflow_started": now_iso},
    }


def validate_request_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    stock_id = state["stock_id"]
    user_id = state.get("user_id")
    period_norm = normalize_analysis_period(state.get("analysis_period"))

    db = SessionLocal()
    try:
        stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
        if not stock:
            err = f"Invalid request: Stock ID {stock_id} not found."
            node_upd = {"validate_request": _node_meta("FAILED", err, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
            merge_workflow_progress(wf_id, node_update=node_upd)
            return {
                "route_reason": "INVALID_REQUEST",
                "errors": [err],
                "node_statuses": node_upd,
            }
        if user_id is not None:
            usr = db.query(models.User).filter(models.User.id == user_id, models.User.is_active.is_(True)).first()
            if not usr:
                err = "Invalid request: Authenticated user account is missing or inactive."
                node_upd = {"validate_request": _node_meta("FAILED", err, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
                merge_workflow_progress(wf_id, node_update=node_upd)
                return {
                    "route_reason": "INVALID_REQUEST",
                    "errors": [err],
                    "node_statuses": node_upd,
                }
        identity = {
            "id": stock.id,
            "ticker": stock.ticker,
            "company_name": stock.name,
            "exchange": stock.exchange,
            "sector": stock.sector,
        }
    finally:
        db.close()

    node_upd = {"validate_request": _node_meta("COMPLETED", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    merge_workflow_progress(wf_id, node_update=node_upd)
    return {
        "analysis_period": period_norm,
        "stock_identity": identity,
        "route_reason": None,
        "node_statuses": node_upd,
    }


def prepare_data_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    stock_id = state["stock_id"]
    period_norm = state.get("analysis_period") or "1y"
    warnings: List[str] = []

    merge_workflow_progress(wf_id, node_update={"prepare_data": _node_meta("RUNNING", started_at=started_iso)})

    db = SessionLocal()
    try:
        stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
        if stock:
            try:
                fn = data_service.ensure_stock_data_available
                sig = inspect.signature(fn)
                if "parallel_collect" in sig.parameters:
                    res = fn(db, stock, period=period_norm, include_documents=True, parallel_collect=True)
                else:
                    res = fn(db, stock, period=period_norm)
                for w in (res.get("freshness_warnings") or []):
                    warnings.append(str(w))
            except Exception as exc:
                warnings.append(f"Data refresh warning ({type(exc).__name__}); proceeding with stored PostgreSQL records.")
    finally:
        db.close()

    node_upd = {"prepare_data": _node_meta("COMPLETED", "; ".join(warnings) if warnings else None, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    merge_workflow_progress(wf_id, node_update=node_upd, **(({"warnings": warnings}) if warnings else {}))
    return {
        "warnings": warnings,
        "node_statuses": node_upd,
    }


def capture_shared_snapshot_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    stock_id = state["stock_id"]
    period_norm = state.get("analysis_period") or "1y"

    db = SessionLocal()
    try:
        snap = research_persistence_service.capture_comprehensive_workflow_snapshot(
            db, stock_id, analysis_period=period_norm
        )
    finally:
        db.close()

    ref_id = state.get("snapshot_ref_id") or f"snapref-{wf_id}"
    register_workflow_snapshot(ref_id, snap)

    counts = snap["dataset_counts"]
    fingerprints = snap["agent_input_fingerprints"]
    snap_id = snap["workflow_input_snapshot_id"]
    capture_time = snap["snapshot_capture_time"]
    coverage_lim = {
        "dataset_counts": counts,
        "data_freshness": snap["data_freshness"],
        "snapshot_capture_time": capture_time,
    }

    has_any_data = (
        counts.get("metrics_count", 0) > 0
        or counts.get("all_prices_count", 0) > 0
        or counts.get("all_news_count", 0) > 0
    )

    if not has_any_data:
        warn = "Zero stored market prices, financial metrics, or news articles found; routing to insufficient-data consolidated disclosure."
        node_upd = {"capture_shared_snapshot": _node_meta("COMPLETED", warn, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
        agent_upd = {
            k: {"status": "INSUFFICIENT_DATA", "cache_reused": False, "ai_available": False}
            for k in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK")
        }
        merge_workflow_progress(
            wf_id,
            node_update=node_upd,
            agent_status_update=agent_upd,
            workflow_input_snapshot_id=snap_id,
            snapshot_capture_time=datetime.datetime.fromisoformat(capture_time),
            agent_input_fingerprints=fingerprints,
            data_coverage_limitations=coverage_lim,
        )
        return {
            "workflow_input_snapshot_id": snap_id,
            "snapshot_capture_time": capture_time,
            "snapshot_ref_id": ref_id,
            "stock_identity": snap["stock_identity"],
            "agent_input_fingerprints": fingerprints,
            "data_coverage_limitations": coverage_lim,
            "agent_execution_statuses": agent_upd,
            "warnings": [warn],
            "route_reason": "INSUFFICIENT_ALL_DATA",
            "node_statuses": node_upd,
        }

    node_upd = {"capture_shared_snapshot": _node_meta("COMPLETED", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        workflow_input_snapshot_id=snap_id,
        snapshot_capture_time=datetime.datetime.fromisoformat(capture_time),
        agent_input_fingerprints=fingerprints,
        data_coverage_limitations=coverage_lim,
    )
    return {
        "workflow_input_snapshot_id": snap_id,
        "snapshot_capture_time": capture_time,
        "snapshot_ref_id": ref_id,
        "stock_identity": snap["stock_identity"],
        "agent_input_fingerprints": fingerprints,
        "data_coverage_limitations": coverage_lim,
        "route_reason": None,
        "node_statuses": node_upd,
    }


def _run_specialist_agent(
    state: WorkflowState,
    agent_key: str,
    contract_state_field: str,
    node_name: str,
    agent_singleton: Any,
    peer_signals: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    wf_id = state["workflow_id"]
    stock_id = state["stock_id"]
    user_id = state.get("user_id")
    session_id = state.get("session_id") or (f"user-{user_id}" if user_id is not None else None)
    period_norm = state.get("analysis_period") or "1y"
    force_refresh = bool(state.get("force_refresh", False))
    task_id = state.get("research_task_id")
    snap_id = (state.get("agent_input_fingerprints") or {}).get(agent_key) or state.get("workflow_input_snapshot_id")
    meth_ver = METHODOLOGY_VERSIONS.get(agent_key, "v1")
    deadline = float(state.get("deadline_epoch") or (time.monotonic() + WORKFLOW_DEADLINE_SECONDS))

    snap = get_workflow_snapshot(state.get("snapshot_ref_id"))
    bundle = (snap.get("agent_bundles") or {}).get(agent_key) if snap else None

    started_iso = _now_iso()
    t0 = time.monotonic()

    merge_workflow_progress(
        wf_id,
        node_update={node_name: _node_meta("RUNNING", started_at=started_iso)},
        agent_status_update={agent_key: {"status": "RUNNING", "cache_reused": False, "started_at": started_iso}},
    )

    last_exc: Optional[Exception] = None
    result: Optional[Dict[str, Any]] = None
    max_attempts = 2

    for attempt in range(max_attempts):
        if time.monotonic() > deadline:
            last_exc = TimeoutError(f"Workflow deadline exceeded before running {agent_key}.")
            break
        db = SessionLocal()
        try:
            kwargs: Dict[str, Any] = {
                "session_id": session_id,
                "force_refresh": force_refresh,
                "user_id": user_id,
                "analysis_period": period_norm,
                "pre_captured_bundle": bundle,
                "parent_research_task_id": task_id,
            }
            if peer_signals is not None:
                kwargs["peer_signals"] = peer_signals
            with gemini_user_id_scope(db, user_id):
                result = agent_singleton.analyze(db, stock_id, **kwargs)
            if time.monotonic() > deadline:
                logger.warning(f"Workflow {wf_id} node {node_name} completed past deadline.")
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            logger.warning(f"Workflow {wf_id} node {node_name} attempt {attempt + 1} failed: {exc}")
            if attempt + 1 < max_attempts and time.monotonic() + 2.0 < deadline:
                time.sleep(0.2)
        finally:
            db.close()

    ended_iso = _now_iso()
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    if last_exc is not None or result is None:
        err_msg = f"{agent_key} execution failed: {type(last_exc).__name__ if last_exc else 'Unknown'}: {last_exc}"
        contract = _build_failure_contract(
            agent_key, state.get("stock_identity") or {}, period_norm, snap_id, meth_ver, err_msg
        )
        agent_st = {
            agent_key: {
                "status": "FAILED",
                "cache_reused": False,
                "ai_available": False,
                "result_id": None,
                "error": err_msg,
                "started_at": started_iso,
                "completed_at": ended_iso,
                "elapsed_ms": elapsed_ms,
            }
        }
        node_upd = {node_name: _node_meta("FAILED", err_msg, started_at=started_iso, completed_at=ended_iso, elapsed_ms=elapsed_ms)}
        merge_workflow_progress(wf_id, node_update=node_upd, agent_status_update=agent_st, errors_append=[err_msg])
        return {
            contract_state_field: contract,
            "agent_execution_statuses": agent_st,
            "agent_result_ids": {agent_key: None},
            "errors": [err_msg],
            "node_statuses": node_upd,
            "execution_timestamps": {f"{node_name}_started": started_iso, node_name: ended_iso},
        }

    contract = result.get("agent_contract")
    if not isinstance(contract, dict):
        contract = _build_failure_contract(
            agent_key, state.get("stock_identity") or {}, period_norm, snap_id, meth_ver, "Missing agent_contract"
        )
    exec_status = str(contract.get("execution_status") or "COMPLETED")
    cache_reused = bool(result.get("cache_reused", False))
    ai_avail = bool(contract.get("ai_available", False))
    persisted_id = result.get("persisted_result_id")

    agent_st = {
        agent_key: {
            "status": exec_status,
            "cache_reused": cache_reused,
            "ai_available": ai_avail,
            "result_id": persisted_id,
            "methodology_version": contract.get("methodology_version"),
            "input_snapshot_id": contract.get("input_snapshot_id"),
            "started_at": started_iso,
            "completed_at": ended_iso,
            "elapsed_ms": elapsed_ms,
        }
    }
    res_ids = {agent_key: persisted_id}
    node_upd = {node_name: _node_meta(exec_status, started_at=started_iso, completed_at=ended_iso, elapsed_ms=elapsed_ms)}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        agent_status_update=agent_st,
        linked_result_update=res_ids,
    )
    return {
        contract_state_field: contract,
        "agent_execution_statuses": agent_st,
        "agent_result_ids": res_ids,
        "node_statuses": node_upd,
        "execution_timestamps": {f"{node_name}_started": started_iso, node_name: ended_iso},
    }


def fundamental_node(state: WorkflowState) -> Dict[str, Any]:
    return _run_specialist_agent(
        state, "FUNDAMENTAL", "fundamental_contract", "fundamental_node", fundamental_agent
    )


def technical_node(state: WorkflowState) -> Dict[str, Any]:
    return _run_specialist_agent(
        state, "TECHNICAL", "technical_contract", "technical_node", technical_agent
    )


def news_sentiment_node(state: WorkflowState) -> Dict[str, Any]:
    return _run_specialist_agent(
        state, "NEWS_SENTIMENT", "sentiment_contract", "news_sentiment_node", news_sentiment_agent
    )


def specialist_join_node(state: WorkflowState) -> Dict[str, Any]:
    wf_id = state["workflow_id"]
    statuses = state.get("agent_execution_statuses") or {}
    upstream_keys = ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT")
    failed_count = sum(1 for k in upstream_keys if (statuses.get(k) or {}).get("status") == "FAILED")

    if failed_count == len(upstream_keys):
        err = "All three upstream specialist agents failed; aborting downstream synthesis."
        node_upd = {"specialist_join": _node_meta("FAILED", err)}
        merge_workflow_progress(wf_id, node_update=node_upd)
        return {
            "route_reason": "ALL_UPSTREAM_FAILED",
            "errors": [err],
            "node_statuses": node_upd,
        }

    node_upd = {"specialist_join": _node_meta("COMPLETED")}
    merge_workflow_progress(wf_id, node_update=node_upd)
    return {
        "route_reason": None,
        "node_statuses": node_upd,
    }


def risk_analysis_node(state: WorkflowState) -> Dict[str, Any]:
    peer_signals = {
        "FUNDAMENTAL": state.get("fundamental_contract"),
        "TECHNICAL": state.get("technical_contract"),
        "NEWS_SENTIMENT": state.get("sentiment_contract"),
    }
    return _run_specialist_agent(
        state,
        "RISK",
        "risk_contract",
        "risk_analysis",
        risk_agent,
        peer_signals=peer_signals,
    )


def conflict_detection_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    conflicts = detect_cross_agent_conflicts(
        state.get("fundamental_contract"),
        state.get("technical_contract"),
        state.get("sentiment_contract"),
        state.get("risk_contract"),
        analysis_period=state.get("analysis_period") or "1y",
    )

    statuses = state.get("agent_execution_statuses") or {}
    all_keys = ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK")
    st_values = [str((statuses.get(k) or {}).get("status") or "FAILED").upper() for k in all_keys]

    if state.get("route_reason") == "INSUFFICIENT_ALL_DATA" or all(s == "FAILED" for s in st_values):
        wf_status = "PARTIAL" if state.get("route_reason") == "INSUFFICIENT_ALL_DATA" else "FAILED"
    elif any(s in ("FAILED", "INSUFFICIENT_DATA") for s in st_values):
        wf_status = "PARTIAL"
    else:
        wf_status = "COMPLETED"

    node_upd = {"conflict_detection": _node_meta("COMPLETED", f"{len(conflicts)} conflict(s) identified", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        detected_conflicts=conflicts,
    )
    return {
        "detected_conflicts": conflicts,
        "workflow_status": wf_status,
        "node_statuses": node_upd,
        "execution_timestamps": {"conflict_detection": _now_iso()},
    }


def supervisor_synthesis_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    repair_attempts = int(state.get("synthesis_repair_attempts") or 0)
    use_gemini = (repair_attempts == 0) and (state.get("route_reason") != "INSUFFICIENT_ALL_DATA")
    deadline = float(state.get("deadline_epoch") or (time.monotonic() + WORKFLOW_DEADLINE_SECONDS))
    if time.monotonic() + 2.0 > deadline:
        use_gemini = False

    contracts = {
        "FUNDAMENTAL": state.get("fundamental_contract"),
        "TECHNICAL": state.get("technical_contract"),
        "NEWS_SENTIMENT": state.get("sentiment_contract"),
        "RISK": state.get("risk_contract"),
    }
    conflicts = list(state.get("detected_conflicts") or [])
    statuses = state.get("agent_execution_statuses") or {}
    res_ids = state.get("agent_result_ids") or {}
    meth_vers = state.get("methodology_versions") or {}

    snap = get_workflow_snapshot(state.get("snapshot_ref_id")) or {}
    source_provenance = snap.get("source_provenance")

    merge_workflow_progress(wf_id, node_update={"supervisor_synthesis": _node_meta("RUNNING", started_at=started_iso)})

    db_auth = SessionLocal()
    try:
        with gemini_user_id_scope(db_auth, state.get("user_id")):
            report_dict, ai_used, model_name, extra_warns = synthesize_supervisor_and_build_report(
                stock_identity=state.get("stock_identity") or {},
                analysis_period=state.get("analysis_period") or "1y",
                snapshot_capture_time=state.get("snapshot_capture_time"),
                workflow_input_snapshot_id=state.get("workflow_input_snapshot_id"),
                workflow_status=state.get("workflow_status") or "COMPLETED",
                contracts=contracts,
                conflicts=conflicts,
                agent_statuses=statuses,
                linked_result_ids=res_ids,
                methodology_versions=meth_vers,
                errors=list(state.get("errors") or []),
                warnings=list(state.get("warnings") or []),
                use_gemini=use_gemini,
                source_provenance=source_provenance,
            )
    finally:
        db_auth.close()

    node_upd = {"supervisor_synthesis": _node_meta("COMPLETED", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        ai_available=ai_used,
        model_name=model_name,
    )
    return {
        "consolidated_report": report_dict,
        "warnings": extra_warns,
        "node_statuses": node_upd,
        "execution_timestamps": {"supervisor_synthesis": _now_iso()},
    }


def validate_report_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    report = state.get("consolidated_report")
    repair_attempts = int(state.get("synthesis_repair_attempts") or 0)

    try:
        validated = ConsolidatedResearchReportSchema.model_validate(report or {})
        report_clean = validated.model_dump()
        schema_ver = str(report_clean.get("report_schema_version") or "1.0")
        ev_lim = report_clean.get("evidence_and_limitations") or {}
        sup_meta = report_clean.get("company_and_context") or {}
        warns = [str(w) for w in (state.get("warnings") or [])]
        grounding_rejected = any("grounding" in w.lower() or "repaired" in w.lower() or "fallback" in w.lower() for w in warns)
        val_telemetry = {
            "output_schema_version": schema_ver,
            "schema_validation_status": "PASSED",
            "grounding_validation_status": "FALLBACK_APPLIED" if grounding_rejected else "PASSED",
            "repair_attempted": repair_attempts > 0,
            "repair_attempts_count": repair_attempts,
            "fallback_used": bool(not sup_meta.get("ai_available", False) or grounding_rejected),
            "persistence_status": "PENDING",
            "limitations_count": len(ev_lim.get("methodology_notes") or []) + len(ev_lim.get("data_coverage_warnings") or []),
        }
        node_upd = {"validate_report": _node_meta("COMPLETED", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
        merge_workflow_progress(wf_id, node_update=node_upd, validation_telemetry=val_telemetry)
        return {
            "consolidated_report": report_clean,
            "route_reason": None,
            "node_statuses": node_upd,
        }
    except Exception as exc:
        err = f"Consolidated report schema validation failed: {exc}"
        logger.warning(f"Workflow {wf_id}: {err}")
        if repair_attempts < 1:
            node_upd = {"validate_report": _node_meta("RETRYING", err, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
            merge_workflow_progress(wf_id, node_update=node_upd)
            return {
                "synthesis_repair_attempts": repair_attempts + 1,
                "route_reason": "REPAIR_DETERMINISTIC",
                "warnings": [f"Repaired consolidated report deterministically after validation notice: {err}"],
                "node_statuses": node_upd,
            }
        node_upd = {"validate_report": _node_meta("FAILED", err, started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
        merge_workflow_progress(wf_id, node_update=node_upd)
        return {
            "route_reason": "REPORT_INVALID",
            "workflow_status": "FAILED",
            "errors": [err],
            "node_statuses": node_upd,
        }


def persist_report_node(state: WorkflowState) -> Dict[str, Any]:
    t0 = time.monotonic()
    started_iso = _now_iso()
    wf_id = state["workflow_id"]
    wf_status = state.get("workflow_status") or "COMPLETED"
    report_payload = state.get("consolidated_report")
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    rep_gen_dt = now_dt
    rep_gen_str = ((report_payload or {}).get("company_and_context") or {}).get("report_generated_at")
    if isinstance(rep_gen_str, str) and rep_gen_str:
        try:
            rep_gen_dt = datetime.datetime.fromisoformat(rep_gen_str.replace("Z", "+00:00"))
        except Exception:
            rep_gen_dt = now_dt

    is_persisted_flag = bool(report_payload is not None and wf_status in ("COMPLETED", "PARTIAL"))
    rep_schema_ver = str((report_payload or {}).get("report_schema_version") or "1.0")
    repair_attempts = int(state.get("synthesis_repair_attempts") or 0)
    warns = [str(w) for w in (state.get("warnings") or [])]
    fallback_or_repaired = repair_attempts > 0 or any("grounding" in w.lower() or "fallback" in w.lower() for w in warns)
    final_val_telemetry = {
        "output_schema_version": rep_schema_ver,
        "schema_validation_status": "PASSED" if report_payload is not None else "FAILED",
        "grounding_validation_status": "FALLBACK_APPLIED" if fallback_or_repaired else "PASSED",
        "repair_attempted": repair_attempts > 0,
        "repair_attempts_count": repair_attempts,
        "fallback_used": fallback_or_repaired,
        "persistence_status": "PERSISTED" if is_persisted_flag else "NOT_PERSISTED",
    }
    node_upd = {"persist_report": _node_meta("COMPLETED", started_at=started_iso, completed_at=_now_iso(), elapsed_ms=int((time.monotonic() - t0) * 1000))}
    persisted_ok = merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        execution_status=wf_status,
        consolidated_report=report_payload,
        is_report_persisted=is_persisted_flag,
        report_generated_at=rep_gen_dt if is_persisted_flag else None,
        detected_conflicts=list(state.get("detected_conflicts") or []),
        linked_result_ids=state.get("agent_result_ids") or {},
        agent_execution_statuses=state.get("agent_execution_statuses") or {},
        errors=list(state.get("errors") or []),
        warnings=list(state.get("warnings") or []),
        data_coverage_limitations=state.get("data_coverage_limitations") or {},
        validation_telemetry=final_val_telemetry,
        completed_at=now_dt,
    )
    if not persisted_ok:
        err_msg = "Database persistence failed while committing the consolidated research report."
        node_upd = {"persist_report": _node_meta("FAILED", err_msg)}
        merge_workflow_progress(
            wf_id,
            allow_terminal_overwrite=True,
            node_update=node_upd,
            execution_status="FAILED",
            consolidated_report=None,
            is_report_persisted=False,
            report_generated_at=None,
            errors_append=[err_msg],
            completed_at=now_dt,
        )
        release_workflow_snapshot(state.get("snapshot_ref_id"))
        return {
            "workflow_status": "FAILED",
            "consolidated_report": None,
            "errors": [err_msg],
            "node_statuses": node_upd,
            "execution_timestamps": {"persist_report": _now_iso()},
        }

    release_workflow_snapshot(state.get("snapshot_ref_id"))
    return {
        "workflow_status": wf_status,
        "node_statuses": node_upd,
        "execution_timestamps": {"persist_report": _now_iso()},
    }


def fail_workflow_node(state: WorkflowState) -> Dict[str, Any]:
    wf_id = state["workflow_id"]
    errs = list(state.get("errors") or ["Workflow execution aborted due to invalid inputs or unrecoverable error."])
    node_upd = {"fail_workflow": _node_meta("FAILED", errs[-1])}
    merge_workflow_progress(
        wf_id,
        node_update=node_upd,
        execution_status="FAILED",
        errors=errs,
        warnings=list(state.get("warnings") or []),
        completed_at=datetime.datetime.now(datetime.timezone.utc),
    )
    release_workflow_snapshot(state.get("snapshot_ref_id"))
    return {
        "workflow_status": "FAILED",
        "errors": errs,
        "node_statuses": node_upd,
        "execution_timestamps": {"fail_workflow": _now_iso()},
    }
