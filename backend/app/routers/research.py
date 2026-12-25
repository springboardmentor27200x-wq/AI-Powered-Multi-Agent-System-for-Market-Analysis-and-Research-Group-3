"""Start and inspect owner-scoped, durable research."""

from datetime import UTC

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.deps import get_current_user, require_owned_task_or_404
from app.errors import AppError
from app.models import AgentResult, Instrument, ResearchReport, ResearchTask, User
from app.routers.instruments import get_instrument
from app.schemas.reports import (
    AgentProgress,
    ReportContent,
    ReportList,
    ReportSummary,
    ResearchRequest,
    SavedReport,
    TaskAccepted,
    TaskProgress,
)
from app.services.research_queue import enqueue, visible_tasks
from app.services.supervisor import (
    scope_note_for_plan,
    skipped_sections_for_plan,
)
from app.services.usage import total_usage

router = APIRouter(tags=["research"])


@router.post("/research", status_code=202)
def start_research(
    body: ResearchRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TaskAccepted:
    instrument = get_instrument(body.instrument_id, db)
    task_id = enqueue(db, user.id, instrument, body, settings)
    request.app.state.research_worker.wake.set()
    return TaskAccepted(task_id=task_id)


@router.get("/research/{task_id}")
def task_progress(
    task_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> TaskProgress:
    task = require_owned_task_or_404(db, task_id, user, visible_tasks(settings.provider_mode))
    rows = db.execute(
        select(
            AgentResult.agent_name,
            AgentResult.status,
            AgentResult.attempts,
            AgentResult.error_message,
            AgentResult.output_json["result"]["status"].as_string(),
            AgentResult.output_json["usage"].label("usage"),
        )
        .where(AgentResult.task_id == task.id)
        .order_by(AgentResult.id)
    ).all()
    plan = [name for name, *_ in rows]
    report = next((row for row in rows if row.agent_name == "report"), None)
    elapsed = task.completed_at - task.created_at if task.completed_at else None
    return TaskProgress(
        task_id=task.id,
        elapsed_ms=round(elapsed.total_seconds() * 1000) if elapsed is not None else None,
        model_usage=total_usage(report.attempts, report.usage) if report else None,
        status=task.status,
        error=task.error_message,
        agents=[
            AgentProgress(
                agent=name, status=status, attempts=attempts, quality=quality, error=error
            )
            for name, status, attempts, error, quality, _ in rows
        ],
        report_id=db.scalar(select(ResearchReport.id).where(ResearchReport.task_id == task.id)),
        skipped_sections=skipped_sections_for_plan(plan),
        scope_note=scope_note_for_plan(plan, task.question),
    )


@router.get("/reports", summary="Saved reports for the current user")
def list_reports(
    limit: int = Query(default=20, ge=1, le=100),
    before_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ReportList:
    conditions = [ResearchTask.user_id == user.id, visible_tasks(settings.provider_mode)]
    if before_id is not None:
        conditions.append(ResearchReport.id < before_id)
    rows = db.execute(
        select(
            ResearchReport.id, ResearchReport.task_id, ResearchReport.created_at,
            ResearchReport.summary, ResearchTask.ticker, ResearchTask.requested_period,
            Instrument.name,
        )
        .select_from(ResearchReport)
        .join(ResearchTask, ResearchReport.task_id == ResearchTask.id)
        .outerjoin(Instrument, ResearchTask.instrument_id == Instrument.id)
        .where(*conditions)
        .order_by(ResearchReport.id.desc())
        .limit(limit + 1)
    ).all()
    return ReportList(
        items=[
            ReportSummary(
                report_id=row.id,
                task_id=row.task_id,
                ticker=row.ticker,
                company=row.name or row.ticker,
                period=row.requested_period,
                created_at=row.created_at.replace(tzinfo=UTC),
                summary=row.summary,
            )
            for row in rows[:limit]
        ],
        next_before_id=rows[limit - 1].id if len(rows) > limit else None,
    )


@router.get("/reports/{report_id}")
def saved_report(
    report_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> SavedReport:
    row = db.scalar(
        select(ResearchReport)
        .join(ResearchTask)
        .where(
            ResearchReport.id == report_id,
            ResearchTask.user_id == user.id,
            visible_tasks(settings.provider_mode),
        )
    )
    if row is None:
        raise AppError(404, "report_not_found", "Research report not found.")
    return SavedReport(
        report_id=row.id,
        task_id=row.task_id,
        created_at=row.created_at.replace(tzinfo=UTC),
        content=ReportContent.model_validate_json(row.report_content),
    )
