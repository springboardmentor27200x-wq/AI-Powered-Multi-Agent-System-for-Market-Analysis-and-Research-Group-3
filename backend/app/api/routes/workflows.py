"""FastAPI endpoints for LangGraph Comprehensive Multi-Agent Research Workflows."""

from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.services.orchestration.pdf_export import (
    ReportPayloadError,
    generate_research_report_pdf,
)
from backend.app.services.orchestration.report_comparison import (
    InvalidComparisonError,
    UnauthorizedComparisonError,
    UnreadyComparisonReportError,
    WorkflowComparisonNotFoundError,
    compare_persisted_reports,
)
from backend.app.services.orchestration.supervisor import research_supervisor_service
from backend.app.services.provider_governance import gemini_user_scope
from backend.app.services.orchestration.workflow_persistence import (
    ConcurrencyLimitError,
    IdempotencyConflictError,
    _RESOLVE_WORKFLOW_LOCK,
    find_eligible_or_active_workflow,
    list_workflows_for_user,
    reconcile_interrupted_workflows,
    serialize_workflow_execution,
)

router = APIRouter(prefix="/research/workflows", tags=["Comprehensive Research Workflows"])


class WorkflowStartRequest(BaseModel):
    stock_id: int = Field(..., ge=1)
    analysis_period: str = Field(default="1y")
    force_refresh: bool = Field(default=False)
    auto_resolve: bool = Field(default=False)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


@router.post("", status_code=status.HTTP_202_ACCEPTED, summary="Start Comprehensive Multi-Agent Research Workflow")
def start_research_workflow(
    payload: WorkflowStartRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_periods = {"1mo", "3mo", "6mo", "1y", "2y", "5y"}
    period_norm = (payload.analysis_period or "1y").strip().lower()
    if period_norm not in allowed_periods:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported analysis_period '{payload.analysis_period}'. Allowed: 1mo, 3mo, 6mo, 1y, 2y, 5y.",
        )

    st_chk = db.query(models.Stock).filter(models.Stock.id == payload.stock_id).first()
    if st_chk and getattr(st_chk, "instrument_type", "EQUITY") != "EQUITY":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Comprehensive company research workflows apply only to listed equities, not market indices.",
        )

    try:
        with gemini_user_scope(current_user), _RESOLVE_WORKFLOW_LOCK:
            if payload.auto_resolve and not payload.force_refresh:
                resolved = find_eligible_or_active_workflow(
                    db=db,
                    stock_id=payload.stock_id,
                    user_id=current_user.id,
                    analysis_period=period_norm,
                    auto_initiate=True,
                )
                r_stat = resolved.get("resolution_status")
                if r_stat in ("IN_FLIGHT_RECONNECTED", "CACHED_VALID", "CACHE_STALE") and resolved.get("workflow"):
                    return resolved["workflow"]
                if r_stat == "CONCURRENCY_LIMITED":
                    raise ConcurrencyLimitError(
                        resolved.get("message") or "Maximum concurrent workflows already active."
                    )
                if r_stat == "MANUAL_REQUIRED" and resolved.get("workflow"):
                    return resolved["workflow"]

            wf = research_supervisor_service.start_workflow(
                db=db,
                stock_id=payload.stock_id,
                user_id=current_user.id,
                analysis_period=period_norm,
                force_refresh=payload.force_refresh,
                idempotency_key=payload.idempotency_key,
            )
            return serialize_workflow_execution(wf)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except IdempotencyConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ConcurrencyLimitError as exc:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    except Exception as exc:
        corr_id = f"wf-{uuid.uuid4().hex[:8]}"
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": "Unable to start comprehensive research workflow right now. Please retry.",
                "error_code": "WORKFLOW_START_ERROR",
                "correlation_id": corr_id,
            },
        )


@router.get("", summary="List Authenticated User Comprehensive Research Workflows")
def list_user_workflows(
    stock_id: Optional[int] = Query(None, description="Optional stock ID filter"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items, total = list_workflows_for_user(
        db=db,
        user_id=current_user.id,
        stock_id=stock_id,
        limit=limit,
        offset=offset,
    )
    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": items,
    }


@router.get("/resolve", summary="Read-Only Cache & Freshness Resolution for Comprehensive Research")
def resolve_research_workflow(
    stock_id: int = Query(..., ge=1),
    analysis_period: str = Query(default="1y"),
    auto_initiate: bool = Query(default=True, description="Policy hint for UI eligibility evaluation only; GET never creates workflows"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    allowed_periods = {"1mo", "3mo", "6mo", "1y", "2y", "5y"}
    period_norm = (analysis_period or "1y").strip().lower()
    if period_norm not in allowed_periods:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported analysis_period '{analysis_period}'. Allowed: 1mo, 3mo, 6mo, 1y, 2y, 5y.",
        )

    try:
        with gemini_user_scope(current_user):
            return find_eligible_or_active_workflow(
                db=db,
                stock_id=stock_id,
                user_id=current_user.id,
                analysis_period=period_norm,
                auto_initiate=auto_initiate,
            )
    except ValueError as exc:
        msg = str(exc)
        if "index" in msg.lower():
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=msg)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=msg)


@router.get("/compare", summary="Compare Two Persisted Comprehensive Research Reports for Same Company")
def compare_research_workflows(
    previous_workflow_id: str = Query(..., min_length=4, max_length=64),
    next_workflow_id: str = Query(..., min_length=4, max_length=64),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return compare_persisted_reports(
            db=db,
            user=current_user,
            previous_workflow_id=previous_workflow_id,
            next_workflow_id=next_workflow_id,
        )
    except WorkflowComparisonNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except UnauthorizedComparisonError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    except UnreadyComparisonReportError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except InvalidComparisonError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/{workflow_id}", summary="Retrieve Comprehensive Workflow Progress & Consolidated Report")
def get_workflow_status(
    workflow_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    reconcile_interrupted_workflows(db)
    wf_id_clean = workflow_id.strip()
    wf = (
        db.query(models.WorkflowExecution)
        .filter(models.WorkflowExecution.workflow_id == wf_id_clean)
        .first()
    )
    if not wf:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research workflow '{workflow_id}' not found.",
        )

    is_admin = (current_user.role or "").upper() == "ADMIN"
    if wf.user_id != current_user.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to another user's research workflow.",
        )

    return serialize_workflow_execution(wf)


@router.get("/{workflow_id}/download", summary="Download Persisted Consolidated Research Report as PDF")
def download_workflow_report_pdf(
    workflow_id: str,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wf_id_clean = workflow_id.strip()
    wf = (
        db.query(models.WorkflowExecution)
        .filter(models.WorkflowExecution.workflow_id == wf_id_clean)
        .first()
    )
    if not wf:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research workflow '{workflow_id}' not found.",
        )

    is_admin = (current_user.role or "").upper() == "ADMIN"
    if wf.user_id != current_user.id and not is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to another user's research report.",
        )

    stock = db.query(models.Stock).filter(models.Stock.id == wf.stock_id).first()
    try:
        pdf_bytes, filename = generate_research_report_pdf(wf=wf, stock=stock)
    except ReportPayloadError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    except ValidationError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Stored consolidated report payload failed schema validation.",
                "error_code": "REPORT_SCHEMA_INVALID",
            },
        )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
