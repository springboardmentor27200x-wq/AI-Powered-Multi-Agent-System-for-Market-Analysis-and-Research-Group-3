"""Admission control and provider isolation shared by the API and worker."""

from sqlalchemy import and_, exists, func, or_, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AgentResult, Instrument, ResearchTask, SourceDocument, TaskStatus
from app.schemas.reports import ResearchRequest
from app.services.rate_limit import reserve, too_many
from app.services.supervisor import plan_research

OPEN = (TaskStatus.PENDING, TaskStatus.RUNNING)


def visible_tasks(mode: str):
    """Older live runs could fall back to fixtures, including interrupted checkpoints."""
    same_mode = ResearchTask.provider_mode == mode
    if mode != "live":
        return same_mode
    recorded_title = "recorded daily adjusted closes for %"
    recorded_source = exists().where(
        SourceDocument.task_id == ResearchTask.id,
        SourceDocument.title.like(recorded_title),
    )
    output = AgentResult.output_json
    recorded_checkpoint = exists().where(
        AgentResult.task_id == ResearchTask.id,
        AgentResult.agent_name.in_(("technical", "risk")),
        or_(
            output["prices"]["source"].as_string() == "recorded",
            output["result"]["sources"][0]["title"].as_string().like(recorded_title),
        ),
    )
    return and_(
        same_mode,
        ~recorded_source,
        or_(ResearchTask.status == TaskStatus.COMPLETED, ~recorded_checkpoint),
    )


def enqueue(
    db: Session, user_id: int, instrument: Instrument, body: ResearchRequest, settings: Settings
) -> int:
    # Serialize admission across API processes. The transaction only holds the lock
    # through the capacity checks and insert, never through graph execution.
    if db.get_bind().dialect.name == "postgresql":
        db.execute(text("SELECT pg_advisory_xact_lock(73152, 0)"))
    else:
        db.execute(text("BEGIN IMMEDIATE"))

    active = (visible_tasks(settings.provider_mode), ResearchTask.status.in_(OPEN))
    owned = (*active, ResearchTask.user_id == user_id)
    duplicate = db.scalar(
        select(ResearchTask.id).where(
            *owned,
            ResearchTask.instrument_id == instrument.id,
            ResearchTask.requested_period == body.period,
            ResearchTask.question == body.question,
        )
    )
    if duplicate is not None:
        db.commit()
        return duplicate

    count = select(func.count()).select_from(ResearchTask)
    if db.scalar(count.where(*owned)) >= settings.research_user_limit:
        raise too_many("active_report_limit", "You already have reports in progress.", 10)
    if db.scalar(count.where(*active)) >= settings.research_queue_limit:
        raise too_many("queue_full", "The research queue is full.", 15)
    reserve(
        db,
        f"report:{user_id}",
        settings.reports_per_hour,
        3600,
        "Hourly report limit reached.",
        code="report_rate_limit",
    )
    task = ResearchTask(
        user_id=user_id,
        instrument_id=instrument.id,
        ticker=instrument.symbol,
        market=instrument.market,
        requested_period=body.period,
        question=body.question,
        provider_mode=settings.provider_mode,
    )
    db.add(task)
    db.flush()
    db.add_all(
        AgentResult(task_id=task.id, agent_name=name) for name in plan_research(body.question)
    )
    db.commit()
    return task.id
