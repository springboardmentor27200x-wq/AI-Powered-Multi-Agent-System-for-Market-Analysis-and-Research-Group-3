"""Milestone 2 endpoints: run the research agents for one of the user's saved tasks.

POST /api/tasks/{task_id}/agents/run-all         run technical, fundamental, news, risk
POST /api/tasks/{task_id}/agents/{agent_name}    run one agent (risk reuses stored results)
GET  /api/tasks/{task_id}/agents                 stored results from earlier runs

Every route requires a JWT and only touches the caller's own tasks.
"""
import logging
from datetime import datetime
from typing import Any, Literal

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from pymongo.database import Database

from app.agents.schemas import AgentOutput
from app.database import get_db
from app.deps import get_analysis_service, get_current_user
from app.models import RESEARCH_TASKS
from app.services.analysis import MAX_PEERS, AnalysisService

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tasks", tags=["analysis"], dependencies=[Depends(get_current_user)])

AgentName = Literal["technical", "fundamental", "news", "risk"]


class RunAllOut(BaseModel):
    task_id: str
    status: str
    results: dict[str, AgentOutput]


class StoredResultOut(BaseModel):
    agent_name: str
    status: str
    error_message: str | None = None
    created_at: datetime
    output: dict[str, Any]


def _own_task(task_id: str, user: dict, db: Database) -> dict:
    not_found = HTTPException(404, "Task not found.")
    try:
        oid = ObjectId(task_id)
    except (InvalidId, TypeError):
        raise not_found
    task = db[RESEARCH_TASKS].find_one({"_id": oid, "user_id": user["_id"]})  # own tasks only
    if not task:
        raise not_found
    return task


def _peers(raw: str) -> tuple[str, ...]:
    items = [p.strip() for p in raw.split(",") if p.strip()]
    if len(items) > MAX_PEERS:
        raise HTTPException(422, f"At most {MAX_PEERS} peers are supported.")
    return tuple(items)


@router.post("/{task_id}/agents/run-all", response_model=RunAllOut)
def run_all_agents(
    task_id: str,
    peers: str = Query("", max_length=200, description="Comma-separated peer tickers, e.g. TCS,INFY"),
    user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
    svc: AnalysisService = Depends(get_analysis_service),
):
    """Runs all four agents in a fixed order. Agent failures do not raise: they come back
    as `failed`/`unavailable` outputs so the dashboard can show what is missing."""
    task = _own_task(task_id, user, db)
    results = svc.run_all(task, _peers(peers))
    return RunAllOut(task_id=task_id, status="analyzed", results=results)


@router.post("/{task_id}/agents/{agent_name}", response_model=AgentOutput)
def run_agent(
    task_id: str,
    agent_name: AgentName,
    peers: str = Query("", max_length=200),
    user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
    svc: AnalysisService = Depends(get_analysis_service),
):
    task = _own_task(task_id, user, db)
    return svc.run_agent(task, agent_name, _peers(peers))


@router.get("/{task_id}/agents", response_model=list[StoredResultOut])
def stored_agent_results(
    task_id: str,
    user: dict = Depends(get_current_user),
    db: Database = Depends(get_db),
    svc: AnalysisService = Depends(get_analysis_service),
):
    task = _own_task(task_id, user, db)
    return [StoredResultOut(agent_name=d["agent_name"], status=d["status"],
                            error_message=d.get("error_message"), created_at=d["created_at"],
                            output=d["output_json"])
            for d in svc.stored_results(task["_id"])]
