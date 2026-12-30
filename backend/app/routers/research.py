"""Milestone 3 endpoints: run the supervised research workflow and read its progress and report.

POST /api/tasks/{id}/research        start the workflow in the background (202)
GET  /api/tasks/{id}/progress        live workflow state: plan, per-agent progress, supervisor events
GET  /api/tasks/{id}/report          the consolidated report (?format=markdown downloads it)
GET  /api/research/capabilities      what is configured (LLM, retry limit)

Every route needs a JWT and only touches the caller's own tasks.
"""
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.analysis.explanations import add_explanations
from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, get_llm, get_workflow_service
from app.llm import LLMClient
from app.routers.analysis import _own_task, _peers
from app.services.analysis import AnalysisService
from app.services.store import ResearchStore
from app.supervisor.supervisor import Supervisor

router = APIRouter(prefix="/api/tasks", tags=["research"], dependencies=[Depends(get_current_user)])
capabilities_router = APIRouter(prefix="/api/research", tags=["research"], dependencies=[Depends(get_current_user)])

STALE_AFTER = timedelta(minutes=15)  # a 'running' workflow older than this died with its server and may be restarted


class ResearchIn(BaseModel):
    question: str = Field("", max_length=300, description="Optional focus, e.g. 'is it risky?'")
    peers: str = Field("", max_length=200, description="Comma-separated peer tickers")


def _still_running(workflow: dict | None) -> bool:
    if not workflow or workflow.get("state") != "running" or not workflow.get("started_at"):
        return False
    try:
        started = datetime.fromisoformat(workflow["started_at"])
    except ValueError:
        return False
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - started < STALE_AFTER


@router.post("/{task_id}/research", status_code=202)
def start_research(task_id: str, body: ResearchIn, background: BackgroundTasks,
                   user: dict = Depends(get_current_user), db: Database = Depends(get_db),
                   svc: AnalysisService = Depends(get_workflow_service), llm: LLMClient | None = Depends(get_llm)) -> dict:
    task = _own_task(task_id, user, db)
    if _still_running(task.get("workflow")):
        raise HTTPException(409, "Research is already running for this task.")
    s = get_settings()
    peers = _peers(body.peers)
    supervisor = Supervisor(svc, ResearchStore(db), llm, max_retries=s.supervisor_max_retries,
                            backoff_seconds=s.supervisor_backoff_seconds)
    first = supervisor.initial_state(task, body.question, peers)
    supervisor.publish(first)                       # so the first poll already sees 'running'
    background.add_task(supervisor.run, task, body.question, peers)
    return supervisor.workflow_doc(first)


@router.get("/{task_id}/progress")
def progress(task_id: str, user: dict = Depends(get_current_user), db: Database = Depends(get_db)) -> dict:
    task = _own_task(task_id, user, db)
    return task.get("workflow") or {"state": "idle"}


@router.get("/{task_id}/report")
def report(task_id: str, format: str = Query("json", pattern="^(json|markdown)$"),
           user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    task = _own_task(task_id, user, db)
    doc = ResearchStore(db).get_report(task["_id"])
    if not doc:
        raise HTTPException(404, "No report yet. Run the research first.")
    if format == "markdown":
        name = re.sub(r"[^A-Za-z0-9._-]", "_", task["ticker"])
        return PlainTextResponse(doc["report_content"], media_type="text/markdown; charset=utf-8",
                                 headers={"Content-Disposition": f'attachment; filename="{name}-research-report.md"'})
    return {"task_id": task_id, "created_at": doc["created_at"], "report": add_explanations(doc["report_json"])}


@capabilities_router.get("/capabilities")
def capabilities(llm: LLMClient | None = Depends(get_llm)) -> dict:
    s = get_settings()
    return {"llm_enabled": llm is not None, "llm_model": getattr(llm, "model", None),
            "max_retries": s.supervisor_max_retries}
