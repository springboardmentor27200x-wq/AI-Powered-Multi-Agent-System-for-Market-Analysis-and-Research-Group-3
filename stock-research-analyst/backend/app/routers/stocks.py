import logging
from collections import defaultdict

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import APIRouter, Depends, HTTPException, Query
from pymongo.database import Database

from app.database import get_db
from app.deps import get_current_user, get_market_service
from app.models import RESEARCH_TASKS, SOURCE_DOCUMENTS, utcnow
from app.schemas import (
    CompanyProfile, HistoryResponse, Interval, Market, Period, PriceBar, SearchResult,
    SourceDocumentOut, SourceInfo, TaskCreate, TaskOut, ValidationIssue, ValidationReport,
)
from app.services.market_data import (
    HistoryResult, MarketDataService, ProviderError, SymbolNotFoundError, market_of,
)

log = logging.getLogger(__name__)
# Every route here requires a valid JWT.
router = APIRouter(prefix="/api", tags=["stocks"], dependencies=[Depends(get_current_user)])


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, ValueError):
        return HTTPException(422, str(exc))
    if isinstance(exc, SymbolNotFoundError):
        return HTTPException(404, str(exc))
    if isinstance(exc, ProviderError):
        return HTTPException(502, str(exc))
    log.exception("Unexpected error")
    return HTTPException(500, "Unexpected server error.")


def _to_history_response(r: HistoryResult) -> HistoryResponse:
    v = r.validation
    bars = [
        PriceBar(date=ts.date(), open=float(row.Open), high=float(row.High),
                 low=float(row.Low), close=float(row.Close), volume=float(row.Volume))
        for ts, row in v.data.iterrows()
    ]
    return HistoryResponse(
        ticker=r.ticker, market=r.market, period=r.period, interval=r.interval,
        currency=r.currency, bars=bars,
        validation=ValidationReport(
            rows_in=v.rows_in, rows_out=v.rows_out, usable=v.usable,
            issues=[ValidationIssue(**i.__dict__) for i in v.issues]),
        source=SourceInfo(provider=r.provider, source_url=r.source_url,
                          retrieved_at=r.retrieved_at, content_hash=r.content_hash),
    )


def _source_out(s: dict) -> SourceDocumentOut:
    return SourceDocumentOut(
        source_id=str(s["_id"]), source_type=s["source_type"], title=s["title"],
        source_url=s.get("source_url"), published_at=s.get("published_at"),
        retrieved_at=s["retrieved_at"], content_hash=s["content_hash"])


def _task_out(t: dict, sources: list[dict]) -> TaskOut:
    return TaskOut(
        task_id=str(t["_id"]), ticker=t["ticker"], market=t["market"],
        requested_period=t["requested_period"], status=t["status"],
        created_at=t["created_at"], completed_at=t.get("completed_at"),
        sources=[_source_out(s) for s in sources])


@router.get("/stocks/search", response_model=list[SearchResult])
def search_stocks(
    q: str = Query(min_length=1, max_length=64),
    market: Market = "NSE",
    svc: MarketDataService = Depends(get_market_service),
):
    try:
        hits = svc.search(q, market)
    except Exception as exc:
        raise _http_error(exc)
    return [SearchResult(symbol=h.symbol, name=h.name, exchange=h.exchange,
                         market=market_of(h.symbol), quote_type=h.quote_type) for h in hits]


@router.get("/stocks/{ticker}/profile", response_model=CompanyProfile)
def get_profile(ticker: str, market: Market = "NSE",
                svc: MarketDataService = Depends(get_market_service)):
    try:
        return CompanyProfile(**svc.profile(ticker, market))
    except Exception as exc:
        raise _http_error(exc)


@router.get("/stocks/{ticker}/history", response_model=HistoryResponse)
def get_history(ticker: str, market: Market = "NSE", period: Period = "1y",
                interval: Interval = "1d",
                svc: MarketDataService = Depends(get_market_service)):
    try:
        return _to_history_response(svc.collect_history(ticker, market, period, interval))
    except Exception as exc:
        raise _http_error(exc)


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(body: TaskCreate, user: dict = Depends(get_current_user),
                db: Database = Depends(get_db),
                svc: MarketDataService = Depends(get_market_service)):
    """Create a research task: collect + validate data, store the source record.

    Milestone 1 stops at 'data_collected'. The supervisor agent takes over from
    this status in Milestone 3.
    """
    try:
        result = svc.collect_history(body.ticker, body.market, body.period, "1d")
    except Exception as exc:
        raise _http_error(exc)

    if not result.validation.usable:
        raise HTTPException(422, "Price data failed validation; see /history for details.")

    task = {"user_id": user["_id"], "ticker": result.ticker, "market": body.market,
            "requested_period": body.period, "status": "data_collected",
            "created_at": utcnow(), "completed_at": None}
    task["_id"] = db[RESEARCH_TASKS].insert_one(task).inserted_id
    source = {
        "task_id": task["_id"], "source_type": "market_data",
        "title": f"{result.ticker} OHLCV, {result.period}, {result.interval} ({result.provider})",
        "source_url": result.source_url, "published_at": None,
        "retrieved_at": result.retrieved_at, "content_hash": result.content_hash,
    }
    try:
        source["_id"] = db[SOURCE_DOCUMENTS].insert_one(source).inserted_id
    except Exception:
        db[RESEARCH_TASKS].delete_one({"_id": task["_id"]})  # no orphaned task
        raise
    return _task_out(task, [source])


@router.get("/tasks", response_model=list[TaskOut])
def list_tasks(limit: int = Query(30, ge=1, le=100), user: dict = Depends(get_current_user),
               db: Database = Depends(get_db)):
    tasks = list(db[RESEARCH_TASKS].find({"user_id": user["_id"]})
                 .sort([("created_at", -1), ("_id", -1)]).limit(limit))
    by_task = defaultdict(list)
    for s in db[SOURCE_DOCUMENTS].find({"task_id": {"$in": [t["_id"] for t in tasks]}}):
        by_task[s["task_id"]].append(s)
    return [_task_out(t, by_task[t["_id"]]) for t in tasks]


@router.get("/tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: str, user: dict = Depends(get_current_user),
             db: Database = Depends(get_db)):
    not_found = HTTPException(404, "Task not found.")
    try:
        oid = ObjectId(task_id)
    except (InvalidId, TypeError):
        raise not_found
    task = db[RESEARCH_TASKS].find_one({"_id": oid, "user_id": user["_id"]})  # own tasks only
    if not task:
        raise not_found
    return _task_out(task, list(db[SOURCE_DOCUMENTS].find({"task_id": oid})))
