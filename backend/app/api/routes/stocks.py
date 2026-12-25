import inspect
import re
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.core.logging import logger
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.stock import StockSearchResponse, StockResponse
from backend.app.schemas.search_history import SearchHistoryCreate
from backend.app.services.stock_search import stock_search_service
from backend.app.services.data_service import data_service
from backend.app.services.search_history_service import search_history_service
from backend.app.services.scheduler import scheduler

router = APIRouter()


@router.get("/search", response_model=StockSearchResponse, summary="Search NSE/BSE Stocks")
def search_stocks(
    q: str = Query(..., min_length=1, description="Company name or stock ticker"),
    exchange: Optional[str] = Query(None, description="Filter by exchange: NSE, BSE, or ALL"),
    record_history: bool = Query(True, description="Persist intentional search event automatically"),
    search_action_id: Optional[str] = Query(None, max_length=64, description="Client idempotency ID for a single search action"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    results = stock_search_service.search(query=q, exchange=exchange, db=db)

    history_id = None
    if record_history:
        try:
            hist = search_history_service.record_search(
                db=db,
                payload=SearchHistoryCreate(
                    session_id=f"user-{current_user.id}",
                    search_action_id=search_action_id,
                    search_query=q,
                    exchange=exchange if exchange and exchange != "ALL" else None,
                    result_count=len(results),
                    status="FOUND" if len(results) > 0 else "NOT_FOUND"
                ),
                user_id=current_user.id
            )
            history_id = hist.id
        except Exception:
            pass

    return StockSearchResponse(
        query=q,
        exchange_filter=exchange,
        total_matches=len(results),
        history_id=history_id,
        results=results
    )


@router.get("/{stock_id}", response_model=StockResponse, summary="Get Company Details by ID")
def get_stock_by_id(
    stock_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stock with ID {stock_id} not found."
        )
    return stock


@router.post("/select", response_model=StockResponse, summary="Select Company for Current User")
def select_stock(
    ticker: str = Query(..., description="Stock ticker symbol (e.g. RELIANCE)"),
    exchange: str = Query("NSE", description="Exchange (NSE or BSE)"),
    bse_code: Optional[str] = Query(None, description="BSE security scrip code"),
    history_id: Optional[int] = Query(None, description="Optional search history ID to update"),
    search_action_id: Optional[str] = Query(None, max_length=64, description="Optional search action ID to update"),
    source_surface: Optional[str] = Query(None, max_length=32, description="Selection surface (QUICK_SELECT, RESEARCH_HISTORY, WORKSPACE_SWITCH)"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    ticker_norm = (ticker or "").strip().upper()
    exchange_norm = (exchange or "NSE").strip().upper()
    if not re.match(r"^[A-Z0-9][A-Z0-9._&-]{0,29}$", ticker_norm) or exchange_norm not in ("NSE", "BSE"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": f"Unsupported or invalid equity ticker/exchange selection ('{ticker_norm}' on '{exchange_norm}').",
                "error_code": "INVALID_COMPANY_SELECTION",
            },
        )

    try:
        stock = stock_search_service.get_or_create_stock(db, ticker=ticker_norm, exchange=exchange_norm, bse_code=bse_code)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": str(exc), "error_code": "INVALID_COMPANY_SELECTION"},
        )
    if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Market indices cannot be selected as company equity research targets.",
                "error_code": "UNSUPPORTED_INDEX_SELECTION",
            },
        )

    # Persist this user's independent workspace selection safely
    try:
        current_user.last_selected_stock_id = stock.id
        db.commit()
        db.refresh(current_user)
    except Exception as exc:
        db.rollback()
        logger.warning(f"Failed persisting selected stock_id={stock.id} for user_id={current_user.id}: {type(exc).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "message": f"Unable to save {stock.ticker} as your active company right now. Please try again.",
                "error_code": "STOCK_SELECTION_PERSIST_ERROR",
            },
        )

    scheduler.touch_stock(stock.id)
    selection_warnings: List[str] = []

    # Associate with an existing search history record only when history_id or search_action_id is provided;
    # otherwise record separate workspace selection telemetry without polluting search_history.
    if history_id or search_action_id:
        try:
            search_history_service.record_selection(
                db=db,
                history_id=history_id,
                stock_id=stock.id,
                session_id=f"user-{current_user.id}",
                user_id=current_user.id,
                search_action_id=search_action_id,
                allow_create_direct=False
            )
        except Exception as exc:
            db.rollback()
            logger.warning(f"Non-fatal search history selection update failure for stock_id={stock.id}: {type(exc).__name__}")
    else:
        try:
            search_history_service.record_workspace_selection(
                db=db,
                stock_id=stock.id,
                user_id=current_user.id,
                source_surface=source_surface or "QUICK_SELECT",
            )
        except Exception as exc:
            db.rollback()
            logger.warning(f"Non-fatal workspace selection telemetry failure for stock_id={stock.id}: {type(exc).__name__}")

    try:
        fn = data_service.ensure_stock_data_available
        sig = inspect.signature(fn)
        if "include_documents" in sig.parameters:
            ensure_res = fn(db, stock, include_documents=False, parallel_collect=True)
        else:
            ensure_res = fn(db, stock)
        if isinstance(ensure_res, dict) and ensure_res.get("freshness_warnings"):
            selection_warnings.extend(str(w) for w in ensure_res["freshness_warnings"])
    except Exception as exc:
        db.rollback()
        logger.warning(f"On-demand data collection failed during select_stock stock_id={stock.id}: {type(exc).__name__}")
        selection_warnings.append(
            "Latest live market refresh was temporarily unavailable; showing stored records if available."
        )

    payload = StockResponse.model_validate(stock)
    if selection_warnings:
        return payload.model_copy(update={"selection_warnings": selection_warnings})
    return payload
