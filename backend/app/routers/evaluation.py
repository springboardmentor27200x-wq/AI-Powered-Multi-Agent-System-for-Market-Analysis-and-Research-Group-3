"""Milestone 4: on-demand quality and operations metrics.

GET /api/evaluation/calculations   calculation-accuracy self-test, independent of any stored data
GET /api/evaluation/summary        this user's agent completion rate, error recovery, response time,
                                   estimated cost and report quality, over their own research tasks

Every number here is either (a) computed fresh from a fixed, known dataset (self-test), or (b) scoped to
the signed-in user's own data: nothing here is a cross-user or admin view.
"""
from fastapi import APIRouter, Depends, Query
from pymongo.database import Database

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user
from app.evaluation.calculations import run_self_test
from app.evaluation.system import evaluate_system

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"], dependencies=[Depends(get_current_user)])


@router.get("/calculations")
def calculations() -> dict:
    return run_self_test()


@router.get("/summary")
def summary(limit: int = Query(None, ge=1, le=200), user: dict = Depends(get_current_user),
           db: Database = Depends(get_db)) -> dict:
    s = get_settings()
    return evaluate_system(db, user["_id"], limit=limit or s.evaluation_max_tasks,
                           input_price_per_mtok=s.anthropic_input_cost_per_mtok,
                           output_price_per_mtok=s.anthropic_output_cost_per_mtok)
