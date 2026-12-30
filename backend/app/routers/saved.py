from fastapi import APIRouter, Depends, HTTPException, Response
from pymongo.database import Database

from app.database import get_db
from app.deps import get_current_user
from app.models import ALERT_RULES, SAVED_STOCKS, utcnow
from app.schemas import SavedStockIn, SavedStockOut
from app.services.market_data import normalize_ticker

router = APIRouter(prefix="/api/saved", tags=["watchlist"])


def _out(d: dict) -> SavedStockOut:
    return SavedStockOut(saved_stock_id=str(d["_id"]), ticker=d["ticker"], market=d["market"],
                         name=d.get("name"), created_at=d["created_at"])


@router.get("", response_model=list[SavedStockOut])
def list_saved(user: dict = Depends(get_current_user), db: Database = Depends(get_db)):
    docs = db[SAVED_STOCKS].find({"user_id": user["_id"]}).sort("created_at", -1)
    return [_out(d) for d in docs]


@router.post("", response_model=SavedStockOut, status_code=201)
def add_saved(body: SavedStockIn, user: dict = Depends(get_current_user),
              db: Database = Depends(get_db)):
    """Idempotent: saving the same stock twice keeps a single entry."""
    try:
        ticker = normalize_ticker(body.ticker, body.market)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    key = {"user_id": user["_id"], "ticker": ticker}
    db[SAVED_STOCKS].update_one(
        key, {"$setOnInsert": {"market": body.market, "name": body.name, "created_at": utcnow()}},
        upsert=True)
    return _out(db[SAVED_STOCKS].find_one(key))


@router.delete("/{ticker}", status_code=204)
def remove_saved(ticker: str, user: dict = Depends(get_current_user),
                 db: Database = Depends(get_db)):
    res = db[SAVED_STOCKS].delete_one({"user_id": user["_id"], "ticker": ticker.strip().upper()})
    if res.deleted_count == 0:
        raise HTTPException(404, "That stock is not in your watchlist.")
    db[ALERT_RULES].delete_many({"user_id": user["_id"], "ticker": ticker.strip().upper()})
    return Response(status_code=204)
