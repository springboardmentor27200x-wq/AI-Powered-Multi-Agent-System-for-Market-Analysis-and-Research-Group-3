import datetime
import time
from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session
from backend.app.api.deps import require_admin
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.db.session import check_db_connection, get_db
from backend.app.schemas.demo import DemoRequestResponse, DemoStatusUpdateRequest
from backend.app.services.db_health_service import (
    compute_global_source_count,
    compute_per_stock_source_counts,
    run_automated_integrity_checks,
)
from backend.app.services.orchestration.workflow_persistence import (
    get_admin_workflow_metrics,
    list_admin_workflows_paginated,
)
from backend.app.services.admin_analytics_service import (
    get_agent_and_workflow_analytics,
    get_api_governance_summary,
    get_copilot_analytics,
    get_platform_overview_analytics,
    get_system_evaluation_summary,
)

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get("/overview", summary="Admin Database & Platform Monitoring Overview")
def get_admin_overview(
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    started = time.perf_counter()
    db_status = check_db_connection()
    now = datetime.datetime.now(datetime.timezone.utc)

    if not db_status.get("connected"):
        corr_id = f"adm-{uuid.uuid4().hex[:8]}"
        logger.warning(f"[{corr_id}] Admin DB connectivity check failed.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"message": "Database service temporarily unavailable.", "error_code": "DB_UNAVAILABLE", "correlation_id": corr_id},
        )

    try:
        total_users = db.query(models.User).count()
        active_sessions = (
            db.query(models.UserSession)
            .filter(
                models.UserSession.revoked_at.is_(None),
                models.UserSession.expires_at > now
            )
            .count()
        )
        successful_logins = (
            db.query(models.LoginHistory)
            .filter(models.LoginHistory.login_status == "SUCCESS")
            .count()
        )
        failed_logins = (
            db.query(models.LoginHistory)
            .filter(models.LoginHistory.login_status != "SUCCESS")
            .count()
        )
        stocks_count = db.query(models.Stock).count()
        market_prices_count = db.query(models.MarketPrice).count()
        financial_metrics_count = db.query(models.FinancialMetric).count()
        financial_documents_count = db.query(models.FinancialDocument).count()
        financial_news_count = db.query(models.FinancialNews).count()
        search_history_count = db.query(models.SearchHistory).count()
        research_tasks_count = db.query(models.ResearchTask).count()
        agent_results_count = db.query(models.AgentResult).count()
        pending_demo_requests = (
            db.query(models.DemoRequest)
            .filter(models.DemoRequest.status == "PENDING")
            .count()
        )
        total_demo_requests = db.query(models.DemoRequest).count()
        recent_jobs = (
            db.query(models.IngestionJob)
            .order_by(desc(models.IngestionJob.started_at))
            .limit(5)
            .all()
        )

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        wf_metrics = get_admin_workflow_metrics(db)

        return {
            "database": {
                "connected": True,
                "dialect": db_status.get("dialect"),
                "version": db_status.get("version"),
                "verification_duration_ms": duration_ms,
                "verified_at": now.isoformat()
            },
            "counts": {
                "registered_users": total_users,
                "active_sessions": active_sessions,
                "successful_logins": successful_logins,
                "failed_logins": failed_logins,
                "stocks": stocks_count,
                "market_prices": market_prices_count,
                "financial_metrics": financial_metrics_count,
                "financial_documents": financial_documents_count,
                "financial_news": financial_news_count,
                "search_history": search_history_count,
                "research_tasks": research_tasks_count,
                "agent_results": agent_results_count,
                "pending_demo_requests": pending_demo_requests,
                "total_demo_requests": total_demo_requests,
                "total_workflows": wf_metrics["total_workflows"],
                "completed_workflows": wf_metrics["completed_workflows"],
                "partial_workflows": wf_metrics["partial_workflows"],
                "failed_workflows": wf_metrics["failed_workflows"],
                "running_workflows": wf_metrics["running_workflows"],
                "interrupted_workflows": wf_metrics["interrupted_workflows"],
                "persisted_reports": wf_metrics["persisted_reports_count"],
                "missing_or_incomplete_reports": wf_metrics["missing_or_incomplete_reports_count"],
                "latest_workflow_at": wf_metrics["latest_workflow_at"],
            },
            "workflows": wf_metrics,
            "recent_ingestion_jobs": [
                {
                    "id": j.id,
                    "job_type": j.job_type,
                    "stock_id": j.stock_id,
                    "status": j.status,
                    "records_ingested": j.records_ingested,
                    "records_skipped": j.records_skipped,
                    "started_at": j.started_at.isoformat() if j.started_at else None,
                    "completed_at": j.completed_at.isoformat() if j.completed_at else None,
                }
                for j in recent_jobs
            ],
            "checked_at": now.isoformat()
        }
    except Exception as e:
        corr_id = f"adm-{uuid.uuid4().hex[:8]}"
        logger.error(f"[{corr_id}] Admin overview query failed: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"message": "Database monitoring telemetry temporarily unavailable.", "error_code": "ADMIN_MONITORING_ERROR", "correlation_id": corr_id},
        )


@router.get("/users", summary="List Registered Users (Sanitized)")
def list_users(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(models.User)
    total = query.count()
    users = query.order_by(desc(models.User.created_at)).offset(offset).limit(limit).all()

    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": u.id,
                "full_name": u.full_name,
                "email": u.email,
                "organization": u.organization,
                "professional_role": u.professional_role,
                "role": u.role,
                "is_active": u.is_active,
                "last_selected_stock_id": u.last_selected_stock_id,
                "created_at": u.created_at.isoformat() if u.created_at else None,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in users
        ]
    }


@router.get("/login-history", summary="List Authentication Activity")
def list_login_history(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: Optional[str] = Query(None),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(models.LoginHistory, models.User).outerjoin(
        models.User, models.LoginHistory.user_id == models.User.id
    )
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(models.LoginHistory.login_status == status_filter.upper())

    total = query.count()
    rows = query.order_by(desc(models.LoginHistory.attempted_at)).offset(offset).limit(limit).all()

    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": lh.id,
                "user_id": lh.user_id,
                "user_name": u.full_name if u else None,
                "attempted_email": lh.attempted_email,
                "login_status": lh.login_status,
                "failure_category": lh.failure_category,
                "attempted_at": lh.attempted_at.isoformat() if lh.attempted_at else None,
            }
            for lh, u in rows
        ]
    }


@router.get("/search-history", summary="List Company Search Activity Across Platform")
def list_admin_search_history(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = (
        db.query(models.SearchHistory, models.User, models.Stock)
        .outerjoin(models.User, models.SearchHistory.user_id == models.User.id)
        .outerjoin(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
    )
    total = query.count()
    rows = query.order_by(desc(models.SearchHistory.searched_at)).offset(offset).limit(limit).all()

    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": sh.id,
                "user_id": sh.user_id,
                "user_name": u.full_name if u else "Anonymous (Legacy)",
                "user_email": u.email if u else None,
                "search_query": sh.search_query,
                "stock_id": sh.stock_id,
                "stock_ticker": s.ticker if s else None,
                "stock_name": s.name if s else None,
                "exchange": sh.exchange or (s.exchange if s else None),
                "result_count": sh.result_count,
                "status": sh.status,
                "searched_at": sh.searched_at.isoformat() if sh.searched_at else None,
                "selected_at": sh.selected_at.isoformat() if sh.selected_at else None,
            }
            for sh, u, s in rows
        ]
    }


@router.get("/demo-requests", summary="List Demo Requests")
def list_demo_requests(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: Optional[str] = Query(None),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = db.query(models.DemoRequest)
    if status_filter and status_filter.upper() != "ALL":
        query = query.filter(models.DemoRequest.status == status_filter.upper())

    total = query.count()
    rows = query.order_by(desc(models.DemoRequest.created_at)).offset(offset).limit(limit).all()

    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": [DemoRequestResponse.model_validate(r) for r in rows]
    }


@router.patch("/demo-requests/{request_id}", response_model=DemoRequestResponse, summary="Update Demo Request Status")
def update_demo_request_status(
    request_id: int,
    payload: DemoStatusUpdateRequest,
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    entry = db.query(models.DemoRequest).filter(models.DemoRequest.id == request_id).first()
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Demo request {request_id} not found."
        )

    entry.status = payload.status
    entry.updated_at = datetime.datetime.now(datetime.timezone.utc)
    db.commit()
    db.refresh(entry)
    return DemoRequestResponse.model_validate(entry)


@router.get("/health-checks", summary="Admin: Automated Database Health & Integrity Verification")
def get_admin_health_checks(
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    return run_automated_integrity_checks(db)


@router.get("/workflows", summary="Admin: Paginated Comprehensive Workflow & Persisted Report Audit")
def list_admin_workflows(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: Optional[str] = Query(None, description="Optional workflow status filter"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    items, total = list_admin_workflows_paginated(
        db=db,
        limit=limit,
        offset=offset,
        status_filter=status_filter,
    )
    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.get("/selection-events", summary="Admin: List Workspace Selection Activity (Quick Select / History Switches)")
def list_workspace_selection_events(
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    query = (
        db.query(models.WorkspaceSelectionEvent, models.User, models.Stock)
        .outerjoin(models.User, models.WorkspaceSelectionEvent.user_id == models.User.id)
        .join(models.Stock, models.WorkspaceSelectionEvent.stock_id == models.Stock.id)
    )
    total = query.count()
    rows = query.order_by(desc(models.WorkspaceSelectionEvent.selected_at)).offset(offset).limit(limit).all()

    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "id": ev.id,
                "user_id": ev.user_id,
                "user_name": u.full_name if u else "Unknown",
                "stock_id": ev.stock_id,
                "ticker": st.ticker,
                "company_name": st.name,
                "source_surface": ev.source_surface,
                "action_id": ev.action_id,
                "selected_at": ev.selected_at.isoformat() if ev.selected_at else None,
            }
            for ev, u, st in rows
        ],
    }


@router.get("/data-sources", summary="Admin Data Sources & Execution Status")
def list_admin_data_sources(
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    sources = db.query(models.DataSource).order_by(models.DataSource.name.asc()).all()
    per_stock_map = compute_per_stock_source_counts(db)
    integrity_report = run_automated_integrity_checks(db)
    recent_tasks = (
        db.query(models.ResearchTask, models.Stock, models.User)
        .join(models.Stock, models.ResearchTask.stock_id == models.Stock.id)
        .outerjoin(models.User, models.ResearchTask.user_id == models.User.id)
        .order_by(desc(models.ResearchTask.created_at))
        .limit(10)
        .all()
    )

    return {
        "sources": [
            {
                "id": s.id,
                "name": s.name,
                "category": s.category,
                "status": s.status,
                "last_successful_retrieval": s.last_successful_retrieval.isoformat() if s.last_successful_retrieval else None,
                "last_failed_retrieval": s.last_failed_retrieval.isoformat() if getattr(s, "last_failed_retrieval", None) else None,
                "record_count": compute_global_source_count(db, s.name) if s.name in per_stock_map else s.record_count,
                "global_stored_count": compute_global_source_count(db, s.name),
                "latest_ingestion_records": getattr(s, "latest_ingestion_records", None),
                "last_stock_id": getattr(s, "last_stock_id", None),
                "last_stock_record_count": getattr(s, "last_stock_record_count", None),
                "per_stock_counts": per_stock_map.get(s.name, []),
                "error_message": s.error_message,
                "updated_at": s.updated_at.isoformat() if s.updated_at else None,
            }
            for s in sources
        ],
        "integrity_checks": integrity_report,
        "recent_research_tasks": [
            {
                "id": t.id,
                "ticker": s.ticker,
                "company_name": s.name,
                "user_name": u.full_name if u else "Anonymous (Legacy)",
                "requested_agents": t.requested_agents,
                "status": t.status,
                "created_at": t.created_at.isoformat() if t.created_at else None,
            }
            for t, s, u in recent_tasks
        ]
    }


@router.get("/analytics/overview", summary="Admin: Phase 4 Platform Overview & Cohort Analytics")
def get_admin_analytics_overview(
    window: str = Query("all", description="IST date window: today, 7d, 30d, all"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return get_platform_overview_analytics(db, window=window)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/analytics/agents", summary="Admin: AI Agent, LangGraph Stage & Validation Analytics")
def get_admin_analytics_agents(
    window: str = Query("all", description="IST date window: today, 7d, 30d, all"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return get_agent_and_workflow_analytics(db, window=window)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/analytics/copilot", summary="Admin: Privacy-Safe Copilot Usage, Latency & Token Analytics")
def get_admin_analytics_copilot(
    window: str = Query("all", description="IST date window: today, 7d, 30d, all"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return get_copilot_analytics(db, window=window)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/analytics/governance", summary="Admin: Provider Telemetry, Quota Budgets, Licensing & Integrity")
def get_admin_analytics_governance(
    window: str = Query("all", description="IST date window: today, 7d, 30d, all"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    try:
        return get_api_governance_summary(db, window=window)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/analytics/evaluation", summary="Admin: Reproducible System Evaluation & Quality Matrix")
def get_admin_analytics_evaluation(
    admin_user: models.User = Depends(require_admin),
):
    return get_system_evaluation_summary()
