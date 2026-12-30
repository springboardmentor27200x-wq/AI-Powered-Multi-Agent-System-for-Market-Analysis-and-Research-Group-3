"""Report-aware assistant. Reports have no user_id, so ownership is always checked through the task."""
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.database import get_db
from app.deps import get_current_user, get_llm
from app.models import ASSISTANT_CONVERSATIONS, RESEARCH_REPORTS, RESEARCH_TASKS, utcnow
from app.services.assistant import answer

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class AskIn(BaseModel):
    task_id: str
    question: str = Field(min_length=3, max_length=500)


def _owned_report(db: Database, task_id: str, user: dict) -> dict:
    task = ObjectId.is_valid(task_id) and db[RESEARCH_TASKS].find_one({"_id": ObjectId(task_id), "user_id": user["_id"]})
    doc = task and db[RESEARCH_REPORTS].find_one({"task_id": task["_id"]})
    if not doc:
        raise HTTPException(404, "Report not found.")
    return doc


@router.get("/reports")
def reports(user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    tasks = {t["_id"]: t for t in db[RESEARCH_TASKS].find({"user_id": user["_id"]}).sort("created_at", -1)}
    docs = db[RESEARCH_REPORTS].find({"task_id": {"$in": list(tasks)}}, {"task_id": 1, "created_at": 1}).sort("created_at", -1).limit(100)
    return [{"task_id": str(d["task_id"]), "ticker": tasks[d["task_id"]]["ticker"],
             "market": tasks[d["task_id"]]["market"], "created_at": d["created_at"]} for d in docs]


@router.post("/ask")
def ask(body: AskIn, user: dict = Depends(get_current_user), db: Database = Depends(get_db), llm=Depends(get_llm)):
    doc = _owned_report(db, body.task_id, user)
    turn = {"question": body.question.strip(), **answer(body.question, doc["report_json"], llm),
            "report_created_at": doc["created_at"], "created_at": utcnow()}
    db[ASSISTANT_CONVERSATIONS].insert_one({**turn, "user_id": user["_id"], "task_id": doc["task_id"]})
    return {**turn, "stale": False}


@router.get("/history")
def history(task_id: str = Query(...), user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    doc = _owned_report(db, task_id, user)
    rows = db[ASSISTANT_CONVERSATIONS].find({"user_id": user["_id"], "task_id": doc["task_id"]},
                                            {"_id": 0, "user_id": 0, "task_id": 0}).sort("created_at", -1).limit(50)
    return [{**r, "stale": r["report_created_at"] != doc["created_at"]} for r in reversed(list(rows))]
