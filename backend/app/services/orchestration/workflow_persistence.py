"""PostgreSQL persistence & restart-interruption reconciliation for LangGraph workflows."""

import datetime
import decimal
import math
import uuid
from threading import Lock, RLock
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.services.provider_governance import is_caller_authorized_for_gemini
from backend.app.services.research_persistence_service import (
    METHODOLOGY_VERSIONS,
    normalize_analysis_period,
    research_persistence_service,
)

WORKER_INSTANCE_ID = f"worker-{uuid.uuid4().hex[:12]}"
_PROGRESS_WRITE_LOCK = Lock()
_RESOLVE_WORKFLOW_LOCK = RLock()
MAX_CONCURRENT_WORKFLOWS_PER_USER = 2
REPORT_SCHEMA_VERSION = "1.0"
SUPERVISOR_METHODOLOGY_VERSION = "sup-v2-grounded"


class ConcurrencyLimitError(Exception):
    """Raised when a user exceeds the active comprehensive workflow limit."""


class IdempotencyConflictError(Exception):
    """Raised when an idempotency key is reused with different workflow parameters."""


def reconcile_interrupted_workflows(db: Session) -> int:
    """
    Transitions stale PENDING/RUNNING workflows created by dead/restarted workers
    to INTERRUPTED so backend restarts never leave orphan permanently-running states.
    """
    now = datetime.datetime.now(datetime.timezone.utc)
    stale_rows = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"]),
            models.WorkflowExecution.worker_instance_id != WORKER_INSTANCE_ID,
        )
        .all()
    )
    if not stale_rows:
        return 0

    for wf in stale_rows:
        wf.execution_status = "INTERRUPTED"
        wf.completed_at = now
        wf.updated_at = now
        errs = list(wf.errors or [])
        msg = "Workflow interrupted by backend server restart before completion."
        if msg not in errs:
            errs.append(msg)
        wf.errors = errs
        if wf.research_task_id:
            task = (
                db.query(models.ResearchTask)
                .filter(models.ResearchTask.id == wf.research_task_id)
                .first()
            )
            if task and task.status in ("PENDING", "RUNNING"):
                task.status = "INTERRUPTED"
                task.completed_at = now
                task.error_details = msg

    db.commit()
    logger.warning(f"Reconciled {len(stale_rows)} interrupted LangGraph workflows from prior worker instances.")
    return len(stale_rows)


def create_or_reuse_workflow(
    db: Session,
    stock_id: int,
    user_id: int,
    analysis_period: str = "1y",
    force_refresh: bool = False,
    idempotency_key: Optional[str] = None,
) -> Tuple[models.WorkflowExecution, bool]:
    """
    Idempotently creates or reuses a WorkflowExecution + single parent ResearchTask.
    Returns (workflow_row, is_newly_created).
    """
    reconcile_interrupted_workflows(db)

    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise ValueError(f"Stock with ID {stock_id} not found.")

    period_norm = normalize_analysis_period(analysis_period)
    idem_clean = idempotency_key.strip()[:128] if idempotency_key and idempotency_key.strip() else None

    if idem_clean:
        existing = (
            db.query(models.WorkflowExecution)
            .filter(
                models.WorkflowExecution.user_id == user_id,
                models.WorkflowExecution.idempotency_key == idem_clean,
            )
            .first()
        )
        if existing:
            if (
                existing.stock_id != stock_id
                or existing.analysis_period != period_norm
                or bool(existing.force_refresh) != bool(force_refresh)
            ):
                raise IdempotencyConflictError(
                    "Idempotency key already used for a different stock, analysis_period, or force_refresh setting."
                )
            return existing, False

    # Reuse an already active in-flight workflow for the same user/stock/period if not force-refreshing
    active_same = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.user_id == user_id,
            models.WorkflowExecution.stock_id == stock_id,
            models.WorkflowExecution.analysis_period == period_norm,
            models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"]),
        )
        .order_by(desc(models.WorkflowExecution.created_at))
        .first()
    )
    if active_same and not force_refresh:
        return active_same, False

    active_count = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.user_id == user_id,
            models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"]),
        )
        .count()
    )
    if active_count >= MAX_CONCURRENT_WORKFLOWS_PER_USER:
        raise ConcurrencyLimitError(
            f"Maximum concurrent workflows ({MAX_CONCURRENT_WORKFLOWS_PER_USER}) already active. Please wait for completion."
        )

    now = datetime.datetime.now(datetime.timezone.utc)
    wf_id = f"wf-{uuid.uuid4().hex[:16]}"
    task = models.ResearchTask(
        stock_id=stock_id,
        user_id=user_id,
        session_id=f"user-{user_id}",
        analysis_period=period_norm,
        requested_agents="COMPREHENSIVE_SUPERVISOR",
        status="PENDING",
        created_at=now,
        started_at=now,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    wf = models.WorkflowExecution(
        workflow_id=wf_id,
        research_task_id=task.id,
        user_id=user_id,
        stock_id=stock_id,
        idempotency_key=idem_clean,
        worker_instance_id=WORKER_INSTANCE_ID,
        analysis_period=period_norm,
        force_refresh=bool(force_refresh),
        execution_status="PENDING",
        node_statuses={},
        agent_execution_statuses={
            "FUNDAMENTAL": {"status": "PENDING", "cache_reused": False},
            "TECHNICAL": {"status": "PENDING", "cache_reused": False},
            "NEWS_SENTIMENT": {"status": "PENDING", "cache_reused": False},
            "RISK": {"status": "PENDING", "cache_reused": False},
        },
        errors=[],
        warnings=[],
        data_coverage_limitations={},
        detected_conflicts=[],
        report_schema_version=REPORT_SCHEMA_VERSION,
        started_at=now,
        created_at=now,
        updated_at=now,
    )
    try:
        db.add(wf)
        db.commit()
        db.refresh(wf)
        return wf, True
    except IntegrityError:
        db.rollback()
        # Clean up unused task row if concurrent insert won the idempotency race
        try:
            db.delete(task)
            db.commit()
        except Exception:
            db.rollback()
        if idem_clean:
            winner = (
                db.query(models.WorkflowExecution)
                .filter(
                    models.WorkflowExecution.user_id == user_id,
                    models.WorkflowExecution.idempotency_key == idem_clean,
                )
                .first()
            )
            if winner:
                return winner, False
        raise


def _json_safe(obj: Any) -> Any:
    """Recursively coerces NumPy scalars, Decimals, dates, and non-finite NaN/Inf floats into strict JSONB-safe Python primitives."""
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, int):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, decimal.Decimal):
        val = float(obj)
        return val if math.isfinite(val) else None
    if isinstance(obj, (datetime.datetime, datetime.date)):
        return obj.isoformat()
    if hasattr(obj, "item") and callable(getattr(obj, "item")):
        try:
            return _json_safe(obj.item())
        except Exception:
            return str(obj)
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_json_safe(v) for v in obj]
    return str(obj)


def _compute_duration_ms(
    started_at: Optional[datetime.datetime],
    completed_at: Optional[datetime.datetime],
) -> Optional[int]:
    if not started_at or not completed_at:
        return None
    s = started_at if started_at.tzinfo else started_at.replace(tzinfo=datetime.timezone.utc)
    c = completed_at if completed_at.tzinfo else completed_at.replace(tzinfo=datetime.timezone.utc)
    return max(0, int((c - s).total_seconds() * 1000))


def merge_workflow_progress(
    workflow_id: str,
    node_update: Optional[Dict[str, Any]] = None,
    agent_status_update: Optional[Dict[str, Any]] = None,
    linked_result_update: Optional[Dict[str, Any]] = None,
    errors_append: Optional[List[str]] = None,
    warnings_append: Optional[List[str]] = None,
    allow_terminal_overwrite: bool = False,
    **scalar_updates: Any,
) -> bool:
    """Thread-safe JSON merge + scalar update for parallel LangGraph node transitions. Returns True on commit."""
    with _PROGRESS_WRITE_LOCK:
        db = SessionLocal()
        try:
            wf = (
                db.query(models.WorkflowExecution)
                .filter(models.WorkflowExecution.workflow_id == workflow_id)
                .first()
            )
            if not wf:
                return False
            # Protect terminal states (COMPLETED, PARTIAL, FAILED, INTERRUPTED) from late worker threads
            if wf.execution_status in ("COMPLETED", "PARTIAL", "FAILED", "INTERRUPTED") and not allow_terminal_overwrite:
                return False
            now = datetime.datetime.now(datetime.timezone.utc)
            if node_update:
                merged_nodes = dict(wf.node_statuses or {})
                merged_nodes.update(_json_safe(node_update))
                wf.node_statuses = merged_nodes
            if agent_status_update:
                merged_agents = dict(wf.agent_execution_statuses or {})
                merged_agents.update(_json_safe(agent_status_update))
                wf.agent_execution_statuses = merged_agents
            if linked_result_update:
                merged_res = dict(wf.linked_result_ids or {})
                linked_res_clean = {k: v for k, v in linked_result_update.items() if v is not None}
                merged_res.update(_json_safe(linked_res_clean))
                if linked_res_clean or wf.linked_result_ids is None:
                    wf.linked_result_ids = merged_res
            if errors_append:
                merged_errs = list(wf.errors or [])
                for err_msg in errors_append:
                    if err_msg and err_msg not in merged_errs:
                        merged_errs.append(err_msg)
                wf.errors = merged_errs
            if warnings_append:
                merged_warns = list(wf.warnings or [])
                for warn_msg in warnings_append:
                    if warn_msg and warn_msg not in merged_warns:
                        merged_warns.append(warn_msg)
                wf.warnings = merged_warns
            for field, val in scalar_updates.items():
                if hasattr(wf, field):
                    if isinstance(val, (dict, list, tuple, set)):
                        setattr(wf, field, _json_safe(val))
                    else:
                        setattr(wf, field, val)
            wf.updated_at = now
            if wf.execution_status in ("COMPLETED", "PARTIAL", "FAILED", "INTERRUPTED") and wf.completed_at is None:
                wf.completed_at = now
            if wf.execution_duration_ms is None and wf.completed_at is not None and wf.started_at is not None:
                wf.execution_duration_ms = _compute_duration_ms(wf.started_at, wf.completed_at)
            if wf.research_task_id:
                task = (
                    db.query(models.ResearchTask)
                    .filter(models.ResearchTask.id == wf.research_task_id)
                    .first()
                )
                if task:
                    task.status = wf.execution_status
                    if wf.completed_at is not None:
                        task.completed_at = wf.completed_at
                    if wf.errors:
                        task.error_details = " | ".join(str(e) for e in wf.errors[:5])
            db.commit()
            return True
        except Exception as exc:
            logger.error(f"Failed merging workflow progress for {workflow_id}: {exc}")
            try:
                db.rollback()
            except Exception:
                pass
            return False
        finally:
            db.close()


def persist_workflow_snapshot_fields(workflow_id: str, **updates: Any) -> None:
    """Thread-safe short-transaction update for workflow progress and terminal report."""
    db = SessionLocal()
    try:
        wf = (
            db.query(models.WorkflowExecution)
            .filter(models.WorkflowExecution.workflow_id == workflow_id)
            .first()
        )
        if not wf:
            return
        now = datetime.datetime.now(datetime.timezone.utc)
        for field, val in updates.items():
            if hasattr(wf, field):
                if isinstance(val, (dict, list, tuple, set)):
                    setattr(wf, field, _json_safe(val))
                else:
                    setattr(wf, field, val)
        wf.updated_at = now
        if wf.execution_status in ("COMPLETED", "PARTIAL", "FAILED", "INTERRUPTED") and wf.completed_at is None:
            wf.completed_at = now

        if wf.research_task_id:
            task = (
                db.query(models.ResearchTask)
                .filter(models.ResearchTask.id == wf.research_task_id)
                .first()
            )
            if task:
                task.status = wf.execution_status
                if wf.completed_at is not None:
                    task.completed_at = wf.completed_at
                if wf.errors:
                    task.error_details = " | ".join(str(e) for e in wf.errors[:5])
        db.commit()
    except Exception as exc:
        logger.error(f"Failed updating workflow {workflow_id}: {exc}")
        try:
            db.rollback()
        except Exception:
            pass
    finally:
        db.close()


def serialize_workflow_execution(wf: models.WorkflowExecution, stock: Optional[models.Stock] = None) -> Dict[str, Any]:
    s_obj = stock or wf.stock
    return {
        "id": wf.id,
        "workflow_id": wf.workflow_id,
        "research_task_id": wf.research_task_id,
        "stock_id": wf.stock_id,
        "ticker": s_obj.ticker if s_obj else None,
        "company_name": s_obj.name if s_obj else None,
        "exchange": s_obj.exchange if s_obj else None,
        "analysis_period": wf.analysis_period,
        "force_refresh": wf.force_refresh,
        "workflow_input_snapshot_id": wf.workflow_input_snapshot_id,
        "snapshot_capture_time": wf.snapshot_capture_time.isoformat() if wf.snapshot_capture_time else None,
        "agent_input_fingerprints": wf.agent_input_fingerprints or {},
        "linked_result_ids": wf.linked_result_ids or {},
        "execution_status": wf.execution_status,
        "node_statuses": wf.node_statuses or {},
        "agent_execution_statuses": wf.agent_execution_statuses or {},
        "errors": wf.errors or [],
        "warnings": wf.warnings or [],
        "data_coverage_limitations": wf.data_coverage_limitations or {},
        "detected_conflicts": wf.detected_conflicts or [],
        "consolidated_report": wf.consolidated_report,
        "methodology_versions": wf.methodology_versions or {},
        "validation_telemetry": getattr(wf, "validation_telemetry", None),
        "report_schema_version": wf.report_schema_version,
        "ai_available": wf.ai_available,
        "model_name": wf.model_name,
        "is_report_persisted": bool(getattr(wf, "is_report_persisted", False) and wf.consolidated_report is not None),
        "execution_duration_ms": (
            getattr(wf, "execution_duration_ms", None)
            if getattr(wf, "execution_duration_ms", None) is not None
            else _compute_duration_ms(wf.started_at, wf.completed_at)
        ),
        "report_generated_at": (
            wf.report_generated_at.isoformat()
            if getattr(wf, "report_generated_at", None)
            else None
        ),
        "started_at": wf.started_at.isoformat() if wf.started_at else None,
        "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
        "created_at": wf.created_at.isoformat() if wf.created_at else None,
        "updated_at": wf.updated_at.isoformat() if wf.updated_at else None,
    }


def list_workflows_for_user(
    db: Session,
    user_id: int,
    stock_id: Optional[int] = None,
    limit: int = 20,
    offset: int = 0,
) -> Tuple[List[Dict[str, Any]], int]:
    reconcile_interrupted_workflows(db)
    query = (
        db.query(models.WorkflowExecution, models.Stock)
        .join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
        .filter(models.WorkflowExecution.user_id == user_id)
    )
    if stock_id:
        query = query.filter(models.WorkflowExecution.stock_id == stock_id)

    total = query.count()
    rows = (
        query.order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = []
    for wf, stk in rows:
        rep = wf.consolidated_report or {}
        exec_summary = ((rep.get("executive_summary") or {}).get("narrative")) if isinstance(rep, dict) else ""
        items.append({
            "workflow_id": wf.workflow_id,
            "research_task_id": wf.research_task_id,
            "stock_id": wf.stock_id,
            "ticker": stk.ticker,
            "company_name": stk.name,
            "exchange": stk.exchange,
            "analysis_period": wf.analysis_period,
            "execution_status": wf.execution_status,
            "ai_available": wf.ai_available,
            "model_name": wf.model_name,
            "is_report_persisted": bool(getattr(wf, "is_report_persisted", False) and wf.consolidated_report is not None),
            "execution_duration_ms": (
                getattr(wf, "execution_duration_ms", None)
                if getattr(wf, "execution_duration_ms", None) is not None
                else _compute_duration_ms(wf.started_at, wf.completed_at)
            ),
            "report_generated_at": (
                wf.report_generated_at.isoformat()
                if getattr(wf, "report_generated_at", None)
                else None
            ),
            "summary": exec_summary or "",
            "linked_result_ids": wf.linked_result_ids or {},
            "conflicts_count": len(wf.detected_conflicts or []),
            "started_at": wf.started_at.isoformat() if wf.started_at else None,
            "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
            "created_at": wf.created_at.isoformat() if wf.created_at else None,
        })
    return items, total


def get_admin_workflow_metrics(db: Session) -> Dict[str, Any]:
    reconcile_interrupted_workflows(db)
    total = db.query(models.WorkflowExecution).count()
    completed = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.execution_status == "COMPLETED").count()
    partial = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.execution_status == "PARTIAL").count()
    failed = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.execution_status == "FAILED").count()
    running = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"])).count()
    interrupted = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.execution_status == "INTERRUPTED").count()
    persisted_reports = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.is_report_persisted.is_(True),
            models.WorkflowExecution.consolidated_report.isnot(None),
        )
        .count()
    )
    missing_or_incomplete_reports = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.execution_status.in_(["COMPLETED", "PARTIAL"]),
            (
                models.WorkflowExecution.consolidated_report.is_(None)
                | models.WorkflowExecution.is_report_persisted.is_(False)
            ),
        )
        .count()
    )
    latest = db.query(models.WorkflowExecution).order_by(desc(models.WorkflowExecution.created_at)).first()

    recent_rows = (
        db.query(models.WorkflowExecution, models.Stock, models.User)
        .join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
        .outerjoin(models.User, models.WorkflowExecution.user_id == models.User.id)
        .order_by(desc(models.WorkflowExecution.created_at))
        .limit(10)
        .all()
    )
    return {
        "total_workflows": total,
        "completed_workflows": completed,
        "partial_workflows": partial,
        "failed_workflows": failed,
        "running_workflows": running,
        "interrupted_workflows": interrupted,
        "persisted_reports_count": persisted_reports,
        "missing_or_incomplete_reports_count": missing_or_incomplete_reports,
        "latest_workflow_at": latest.created_at.isoformat() if latest and latest.created_at else None,
        "recent_workflows": [
            {
                "workflow_id": wf.workflow_id,
                "ticker": st.ticker,
                "company_name": st.name,
                "user_name": u.full_name if u else "Unknown",
                "analysis_period": wf.analysis_period,
                "execution_status": wf.execution_status,
                "is_report_persisted": bool(getattr(wf, "is_report_persisted", False) and wf.consolidated_report is not None),
                "execution_duration_ms": (
                    getattr(wf, "execution_duration_ms", None)
                    if getattr(wf, "execution_duration_ms", None) is not None
                    else _compute_duration_ms(wf.started_at, wf.completed_at)
                ),
                "ai_available": wf.ai_available,
                "model_name": wf.model_name,
                "started_at": wf.started_at.isoformat() if wf.started_at else None,
                "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
            }
            for wf, st, u in recent_rows
        ],
    }


def _evaluate_evidence_freshness(
    db: Session,
    stock_id: int,
    now_utc: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Evaluates stored market price and news retrieval freshness against configured TTL policies,
    respecting weekend EOD market closures and provider cooldowns without mutating DB state.
    """
    ref_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    price_count = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == stock_id)
        .count()
    )
    latest_price = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == stock_id)
        .order_by(desc(models.MarketPrice.date), desc(models.MarketPrice.id))
        .first()
    )
    news_count = (
        db.query(models.FinancialNews)
        .filter(models.FinancialNews.stock_id == stock_id)
        .count()
    )
    latest_news = (
        db.query(models.FinancialNews)
        .filter(models.FinancialNews.stock_id == stock_id)
        .order_by(desc(models.FinancialNews.retrieved_at), desc(models.FinancialNews.published_at), desc(models.FinancialNews.id))
        .first()
    )
    latest_completed_job = (
        db.query(models.IngestionJob)
        .filter(
            models.IngestionJob.stock_id == stock_id,
            models.IngestionJob.status == "COMPLETED",
            models.IngestionJob.completed_at.isnot(None),
        )
        .order_by(desc(models.IngestionJob.completed_at), desc(models.IngestionJob.id))
        .first()
    )
    latest_failed_job = (
        db.query(models.IngestionJob)
        .filter(
            models.IngestionJob.stock_id == stock_id,
            models.IngestionJob.status.in_(["PARTIAL", "FAILED"]),
            models.IngestionJob.completed_at.isnot(None),
        )
        .order_by(desc(models.IngestionJob.completed_at), desc(models.IngestionJob.id))
        .first()
    )

    def _to_utc(dt: Optional[datetime.datetime]) -> Optional[datetime.datetime]:
        if dt is None:
            return None
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=datetime.timezone.utc)

    job_ok_utc = _to_utc(latest_completed_job.completed_at) if latest_completed_job else None
    job_fail_utc = _to_utc(latest_failed_job.completed_at) if latest_failed_job else None

    provider_cooldown_active = False
    if job_fail_utc and (job_ok_utc is None or job_fail_utc > job_ok_utc):
        if (ref_utc - job_fail_utc).total_seconds() < 300.0:
            provider_cooldown_active = True

    reasons: List[str] = []
    missing_metadata = False
    market_stale = False
    news_stale = False
    eff_price_ret: Optional[datetime.datetime] = None
    eff_news_ret: Optional[datetime.datetime] = None

    if price_count > 0:
        if not latest_price or latest_price.retrieved_at is None:
            missing_metadata = True
            reasons.append("Market data retrieval timestamp is missing; freshness cannot be verified.")
        else:
            p_ret = _to_utc(latest_price.retrieved_at)
            eff_price_ret = max(p_ret, job_ok_utc) if (job_ok_utc and p_ret) else p_ret
            market_age_mins = (ref_utc - eff_price_ret).total_seconds() / 60.0 if eff_price_ret else 999999.0

            ist_tz = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
            now_ist = ref_utc.astimezone(ist_tz)
            weekend_covered = False
            if now_ist.weekday() >= 5 and latest_price.date is not None and eff_price_ret is not None:
                last_friday = now_ist.date() - datetime.timedelta(days=(now_ist.weekday() - 4))
                friday_close_utc = datetime.datetime.combine(
                    last_friday, datetime.time(10, 0), tzinfo=datetime.timezone.utc
                )
                if latest_price.date >= last_friday and eff_price_ret >= friday_close_utc:
                    weekend_covered = True

            ttl_mins = float(getattr(settings, "DATA_CACHE_EXPIRY_MINUTES", 60) or 60)
            if not weekend_covered and market_age_mins > ttl_mins:
                market_stale = True
                reasons.append(
                    f"Market price retrieval is {int(round(market_age_mins))}m old (policy {int(ttl_mins)}m)."
                )

    if news_count > 0:
        if not latest_news or latest_news.retrieved_at is None:
            missing_metadata = True
            reasons.append("News retrieval timestamp is missing; freshness cannot be verified.")
        else:
            n_ret = _to_utc(latest_news.retrieved_at)
            eff_news_ret = max(n_ret, job_ok_utc) if (job_ok_utc and n_ret) else n_ret
            news_age_mins = (ref_utc - eff_news_ret).total_seconds() / 60.0 if eff_news_ret else 999999.0
            news_ttl_mins = float(getattr(settings, "NEWS_CACHE_EXPIRY_MINUTES", 30) or 30)
            if news_age_mins > news_ttl_mins:
                news_stale = True
                reasons.append(
                    f"Financial news retrieval is {int(round(news_age_mins))}m old (policy {int(news_ttl_mins)}m)."
                )

    if provider_cooldown_active:
        reasons.append("Recent provider refresh attempt degraded or failed; automatic retry paused.")

    providers_enabled = bool(
        getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True)
        or getattr(settings, "NEWS_PROVIDER_ENABLED", True)
    )
    is_fresh = (not missing_metadata) and (not market_stale) and (not news_stale)
    status_label = "MISSING_METADATA" if missing_metadata else ("FRESH" if is_fresh else "STALE")

    return {
        "is_fresh": is_fresh,
        "status": status_label,
        "reasons": reasons,
        "missing_metadata": missing_metadata,
        "market_stale": market_stale,
        "news_stale": news_stale,
        "market_observation_date": latest_price.date.isoformat() if latest_price and latest_price.date else None,
        "market_retrieved_at": eff_price_ret.isoformat() if eff_price_ret else None,
        "news_retrieved_at": eff_news_ret.isoformat() if eff_news_ret else None,
        "provider_cooldown_active": provider_cooldown_active,
        "refresh_recommended": (not is_fresh) and (not provider_cooldown_active) and providers_enabled,
    }


def find_eligible_or_active_workflow(
    db: Session,
    stock_id: int,
    user_id: int,
    analysis_period: str = "1y",
    auto_initiate: bool = True,
) -> Dict[str, Any]:
    """
    Strictly READ-ONLY cache-first resolver for Comprehensive Research:
    1. Reconnect to any active PENDING/RUNNING workflow for (user_id, stock_id, period).
    2. Otherwise check latest persisted COMPLETED workflow matching current data snapshot,
       methodology versions, AND storage retrieval freshness policies (CACHED_VALID vs CACHE_STALE).
    3. Otherwise report NEEDS_INITIATION (if auto policy applies) or MANUAL_REQUIRED without writing DB rows.
    """
    reconcile_interrupted_workflows(db)
    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise ValueError(f"Stock with ID {stock_id} not found.")
    if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
        raise ValueError("Comprehensive company research workflows apply only to listed equities, not market indices.")

    period_norm = normalize_analysis_period(analysis_period)
    auto_enabled = bool(getattr(settings, "AUTO_COMPREHENSIVE_RESEARCH_ENABLED", True))

    with _RESOLVE_WORKFLOW_LOCK:
        active_wf = (
            db.query(models.WorkflowExecution)
            .filter(
                models.WorkflowExecution.user_id == user_id,
                models.WorkflowExecution.stock_id == stock_id,
                models.WorkflowExecution.analysis_period == period_norm,
                models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"]),
            )
            .order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
            .first()
        )
        if active_wf:
            return {
                "resolution_status": "IN_FLIGHT_RECONNECTED",
                "workflow": serialize_workflow_execution(active_wf),
                "cache_reused": False,
                "cache_stale": False,
                "auto_initiated": False,
                "needs_initiation": False,
                "refresh_recommended": False,
                "auto_research_enabled": auto_enabled,
            }

        snap = research_persistence_service.capture_comprehensive_workflow_snapshot(
            db, stock_id, analysis_period=period_norm
        )
        freshness = _evaluate_evidence_freshness(db, stock_id)
        current_snap_id = snap["workflow_input_snapshot_id"]
        expected_meth = {
            **METHODOLOGY_VERSIONS,
            "SUPERVISOR": SUPERVISOR_METHODOLOGY_VERSION,
            "REPORT_SCHEMA": REPORT_SCHEMA_VERSION,
        }

        latest_persisted = (
            db.query(models.WorkflowExecution)
            .filter(
                models.WorkflowExecution.user_id == user_id,
                models.WorkflowExecution.stock_id == stock_id,
                models.WorkflowExecution.analysis_period == period_norm,
                models.WorkflowExecution.is_report_persisted.is_(True),
                models.WorkflowExecution.execution_status.in_(["COMPLETED", "PARTIAL"]),
            )
            .order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
            .first()
        )

        meth_ok = False
        snap_ok = False
        if latest_persisted and isinstance(latest_persisted.consolidated_report, dict):
            meth_ok = True
            saved_meth = latest_persisted.methodology_versions or {}
            for k, v in expected_meth.items():
                if saved_meth.get(k) != v:
                    meth_ok = False
                    break
            snap_ok = (latest_persisted.workflow_input_snapshot_id == current_snap_id)
            caller_ai_eligible = bool(getattr(settings, "GEMINI_ENABLED", True) and is_caller_authorized_for_gemini()[0])
            ai_upgrade_pending = caller_ai_eligible and (not bool(getattr(latest_persisted, "ai_available", False)))

            if meth_ok and snap_ok and (not ai_upgrade_pending) and latest_persisted.execution_status == "COMPLETED":
                if freshness["is_fresh"]:
                    return {
                        "resolution_status": "CACHED_VALID",
                        "workflow": serialize_workflow_execution(latest_persisted),
                        "cache_reused": True,
                        "cache_stale": False,
                        "auto_initiated": False,
                        "needs_initiation": False,
                        "refresh_recommended": False,
                        "auto_research_enabled": auto_enabled,
                        "current_input_snapshot_id": current_snap_id,
                        "freshness_details": freshness,
                    }
                return {
                    "resolution_status": "CACHE_STALE",
                    "workflow": serialize_workflow_execution(latest_persisted),
                    "cache_reused": False,
                    "cache_stale": True,
                    "auto_initiated": False,
                    "needs_initiation": False,
                    "refresh_recommended": bool(freshness.get("refresh_recommended", False)),
                    "auto_research_enabled": auto_enabled,
                    "current_input_snapshot_id": current_snap_id,
                    "freshness_details": freshness,
                    "message": "; ".join(freshness.get("reasons") or []) or "Stored evidence freshness expired; displaying preserved report.",
                }

        latest_serialized = (
            serialize_workflow_execution(latest_persisted)
            if latest_persisted and isinstance(latest_persisted.consolidated_report, dict)
            else None
        )
        evidence_changed = bool(latest_serialized and (not snap_ok or not meth_ok))

        active_user_count = (
            db.query(models.WorkflowExecution)
            .filter(
                models.WorkflowExecution.user_id == user_id,
                models.WorkflowExecution.execution_status.in_(["PENDING", "RUNNING"]),
            )
            .count()
        )
        if active_user_count >= MAX_CONCURRENT_WORKFLOWS_PER_USER:
            return {
                "resolution_status": "CONCURRENCY_LIMITED",
                "workflow": latest_serialized,
                "cache_reused": False,
                "cache_stale": bool(latest_serialized),
                "evidence_changed": evidence_changed,
                "auto_initiated": False,
                "needs_initiation": False,
                "refresh_recommended": False,
                "auto_research_enabled": auto_enabled,
                "freshness_details": freshness,
                "message": f"Maximum concurrent workflows ({MAX_CONCURRENT_WORKFLOWS_PER_USER}) active; please wait or review saved report.",
            }

        if not auto_initiate or not auto_enabled:
            return {
                "resolution_status": "MANUAL_REQUIRED",
                "workflow": latest_serialized,
                "cache_reused": False,
                "cache_stale": bool(latest_serialized),
                "evidence_changed": evidence_changed,
                "auto_initiated": False,
                "needs_initiation": False,
                "refresh_recommended": False,
                "auto_research_enabled": auto_enabled,
                "current_input_snapshot_id": current_snap_id,
                "freshness_details": freshness,
            }

        return {
            "resolution_status": "NEEDS_INITIATION",
            "workflow": latest_serialized,
            "cache_reused": False,
            "cache_stale": bool(latest_serialized),
            "evidence_changed": evidence_changed,
            "auto_initiated": False,
            "needs_initiation": True,
            "refresh_recommended": False,
            "auto_research_enabled": auto_enabled,
            "current_input_snapshot_id": current_snap_id,
            "period_norm": period_norm,
            "freshness_details": freshness,
        }


def list_admin_workflows_paginated(
    db: Session,
    limit: int = 25,
    offset: int = 0,
    status_filter: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], int]:
    reconcile_interrupted_workflows(db)
    query = (
        db.query(models.WorkflowExecution, models.Stock, models.User)
        .join(models.Stock, models.WorkflowExecution.stock_id == models.Stock.id)
        .outerjoin(models.User, models.WorkflowExecution.user_id == models.User.id)
    )
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(models.WorkflowExecution.execution_status == status_filter.upper())

    total = query.count()
    rows = (
        query.order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
        .offset(offset)
        .limit(limit)
        .all()
    )
    items = [
        {
            "id": wf.id,
            "workflow_id": wf.workflow_id,
            "research_task_id": wf.research_task_id,
            "user_id": wf.user_id,
            "user_name": u.full_name if u else "Unknown",
            "user_email": u.email if u else None,
            "stock_id": wf.stock_id,
            "ticker": st.ticker,
            "company_name": st.name,
            "analysis_period": wf.analysis_period,
            "execution_status": wf.execution_status,
            "is_report_persisted": bool(getattr(wf, "is_report_persisted", False) and wf.consolidated_report is not None),
            "execution_duration_ms": (
                getattr(wf, "execution_duration_ms", None)
                if getattr(wf, "execution_duration_ms", None) is not None
                else _compute_duration_ms(wf.started_at, wf.completed_at)
            ),
            "ai_available": wf.ai_available,
            "model_name": wf.model_name,
            "report_schema_version": wf.report_schema_version or "1.0",
            "methodology_versions": wf.methodology_versions or {},
            "validation_telemetry": getattr(wf, "validation_telemetry", None),
            "supervisor_version": (wf.methodology_versions or {}).get("SUPERVISOR") or "legacy",
            "conflicts_count": len(wf.detected_conflicts or []),
            "linked_result_ids": wf.linked_result_ids or {},
            "report_generated_at": (
                wf.report_generated_at.isoformat()
                if getattr(wf, "report_generated_at", None)
                else None
            ),
            "started_at": wf.started_at.isoformat() if wf.started_at else None,
            "completed_at": wf.completed_at.isoformat() if wf.completed_at else None,
            "created_at": wf.created_at.isoformat() if wf.created_at else None,
        }
        for wf, st, u in rows
    ]
    return items, total
