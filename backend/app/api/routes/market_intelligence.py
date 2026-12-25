"""Authenticated endpoints for Market Intelligence Overview and Stock-to-Stock Comparison."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.services.market_intelligence import (
    get_index_trend,
    get_indian_market_status,
    get_indices_snapshot,
    get_market_movers,
    get_most_searched_companies,
    get_recent_explored_companies,
)
from backend.app.services.stock_comparison import (
    InvalidStockComparisonError,
    StockComparisonNotFoundError,
    build_company_comparison,
)

router = APIRouter(prefix="/market-intelligence", tags=["Market & Comparative Intelligence"])


@router.get("/overview", summary="Market Intelligence Overview (Indices, Status, Movers, Most Searched, Personalized Recents)")
def get_market_overview(
    index_symbol: str = Query("NIFTY50", description="Selected benchmark/index trend symbol"),
    period: str = Query("3mo", description="Index trend period: 1w, 1mo, 3mo, 6mo, 1y"),
    most_searched_window: str = Query("30d", description="Most-searched window: 7d, 30d, all"),
    refresh: bool = Query(False, description="Explicit manual refresh attempt subject to cooldown and provider toggle"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        indices_block = get_indices_snapshot(db, refresh=refresh)
        trend_block = get_index_trend(db, index_symbol=index_symbol, period=period, refresh=False)
        movers_block = get_market_movers(db)
        searched_block = get_most_searched_companies(db, window=most_searched_window)
        recents = get_recent_explored_companies(db, user_id=current_user.id)
        market_status = get_indian_market_status()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))

    return {
        "market_status": market_status,
        "indices": indices_block,
        "index_trend": trend_block,
        "movers": movers_block,
        "most_searched": searched_block,
        "recent_companies": recents,
    }


@router.get("/index-trend", summary="Historical Observations for Supported Market Index")
def get_market_index_trend(
    index_symbol: str = Query("NIFTY50"),
    period: str = Query("3mo"),
    refresh: bool = Query(False),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return get_index_trend(db, index_symbol=index_symbol, period=period, refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))


@router.get("/recent-companies", summary="Personalized Recently Explored Companies for Authenticated User")
def list_recent_companies(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = get_recent_explored_companies(db, user_id=current_user.id)
    return {
        "items": items,
        "default_comparison_pair": (
            {"stock_a_id": items[0]["stock_id"], "stock_b_id": items[1]["stock_id"]}
            if len(items) >= 2
            else None
        ),
    }


@router.get("/compare-stocks", summary="Compare Two Distinct Companies Using Stored Market & Financial Data")
def compare_two_stocks(
    stock_a_id: int = Query(..., ge=1),
    stock_b_id: int = Query(..., ge=1),
    period: str = Query("1y", description="Comparison horizon: 1mo, 3mo, 6mo, 1y"),
    include_benchmark: bool = Query(True, description="Include NIFTY 50 benchmark-relative alignment where available"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return build_company_comparison(
            db=db,
            user_id=current_user.id,
            stock_a_id=stock_a_id,
            stock_b_id=stock_b_id,
            period=period,
            include_benchmark=include_benchmark,
        )
    except StockComparisonNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except InvalidStockComparisonError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
