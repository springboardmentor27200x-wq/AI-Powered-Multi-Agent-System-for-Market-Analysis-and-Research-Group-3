"""Compare the signed-in user's own saved reports."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.database import get_db
from app.deps import get_current_user
from app.models import AGENT_RESULTS
from app.routers.assistant import _owned_report
from app.services.comparison import compare, profile

router = APIRouter(prefix="/api/comparison", tags=["comparison"])


class CompareIn(BaseModel):
    task_ids: list[str] = Field(min_length=2, max_length=4)


def _fiscal_year(db: Database, task_id) -> int | None:
    rows = db[AGENT_RESULTS].find({"task_id": task_id, "agent_name": "fundamental"}).sort("created_at", -1).limit(1)
    history = ((next(iter(rows), {}).get("output_json") or {}).get("artifacts") or {}).get("history") or []
    return max((h["fiscal_year"] for h in history), default=None)


@router.post("")
def run(body: CompareIn, user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    docs = [_owned_report(db, t, user) for t in body.task_ids]
    profiles = [profile(d["report_json"], _fiscal_year(db, d["task_id"])) for d in docs]
    if len({p["ticker"] for p in profiles}) != len(profiles):
        raise HTTPException(422, "Choose reports for different companies.")
    return compare(profiles)
