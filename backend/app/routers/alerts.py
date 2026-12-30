"""Alert rules and history for stocks on the signed-in user's watchlist."""
from typing import Literal

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from pymongo.database import Database

from app.database import get_db
from app.deps import get_current_user, get_market_service
from app.models import ALERT_EVENTS, ALERT_RULES, SAVED_STOCKS, utcnow
from app.services.alerts import check_rules

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class RuleIn(BaseModel):
    ticker: str = Field(max_length=32)
    condition: Literal["price_above", "price_below", "rise_pct", "fall_pct"]
    threshold: float = Field(gt=0, le=1e9, allow_inf_nan=False)


class ActiveIn(BaseModel):
    active: bool


def _clean(d: dict) -> dict:
    d = {k: v for k, v in d.items() if k != "user_id"}
    d["id"] = str(d.pop("_id"))
    return d


def _mine(rule_id: str, user: dict) -> dict:
    if not ObjectId.is_valid(rule_id):
        raise HTTPException(404, "Alert not found.")
    return {"_id": ObjectId(rule_id), "user_id": user["_id"]}


@router.get("")
def rules(user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    return [_clean(d) for d in db[ALERT_RULES].find({"user_id": user["_id"]}).sort("created_at", -1)]


@router.post("", status_code=201)
def create(body: RuleIn, user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    stock = db[SAVED_STOCKS].find_one({"user_id": user["_id"], "ticker": body.ticker.strip().upper()})
    if not stock:
        raise HTTPException(422, "Add the stock to your watchlist first.")
    key = {"user_id": user["_id"], "ticker": stock["ticker"], "condition": body.condition, "threshold": body.threshold}
    if db[ALERT_RULES].find_one(key):
        raise HTTPException(409, "You already have this alert.")
    if db[ALERT_RULES].count_documents({"user_id": user["_id"]}) >= 50:
        raise HTTPException(422, "You can have at most 50 alerts.")
    doc = {**key, "market": stock["market"], "active": True, "created_at": utcnow()}
    db[ALERT_RULES].insert_one(doc)
    return _clean(doc)


@router.post("/check")
def check(user: dict = Depends(get_current_user), db: Database = Depends(get_db), svc=Depends(get_market_service)):
    return check_rules(db, svc, user["_id"])


@router.get("/events")
def events(user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    return [_clean(d) for d in db[ALERT_EVENTS].find({"user_id": user["_id"]}).sort("triggered_at", -1).limit(100)]


@router.put("/{rule_id}", status_code=204)
def set_active(rule_id: str, body: ActiveIn, user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    if not db[ALERT_RULES].update_one(_mine(rule_id, user), {"$set": {"active": body.active}}).matched_count:
        raise HTTPException(404, "Alert not found.")
    return Response(status_code=204)


@router.delete("/{rule_id}", status_code=204)
def delete(rule_id: str, user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    if not db[ALERT_RULES].delete_one(_mine(rule_id, user)).deleted_count:
        raise HTTPException(404, "Alert not found.")
    return Response(status_code=204)
