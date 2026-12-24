
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.schemas.market import (
    HistoricalDataResponse,
    HistoricalPrice,
    StockSearchResult,
)
from app.services.market_data import (
    get_historical_data,
    search_stocks,
)

router = APIRouter(
    prefix="/api/market",
    tags=["Market Data"],
)


@router.get("/search", response_model=list[StockSearchResult])
def search_market_stocks(
    q: str = Query(
        ...,
        min_length=1,
        max_length=100,
        description="Company name or stock ticker symbol",
    ),
    limit: int = Query(
        10,
        ge=1,
        le=20,
        description="Maximum number of search results",
    ),
):
    """
    Search stocks by company name or ticker.

    Example:
        /api/market/search?q=Apple
    """
    try:
        return search_stocks(query=q, limit=limit)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc


@router.get("/history", response_model=HistoricalDataResponse)
def market_history(
    symbol: str = Query(
        ...,
        min_length=1,
        max_length=30,
        description="Stock ticker symbol, such as AAPL",
    ),
    start: date = Query(
        ...,
        description="Start date in YYYY-MM-DD format",
    ),
    end: date = Query(
        ...,
        description="End date in YYYY-MM-DD format; exclusive",
    ),
    interval: Literal["1d", "5d", "1wk", "1mo", "3mo"] = Query(
        "1d",
        description="Historical data interval",
    ),
):
    """
    Retrieve historical market prices.

    Example:
        /api/market/history?symbol=AAPL&start=2024-01-01&end=2025-01-01
    """
    try:
        rows = get_historical_data(
            symbol=symbol,
            start=start,
            end=end,
            interval=interval,
        )

        return HistoricalDataResponse(
            symbol=symbol.upper(),
            interval=interval,
            start_date=start.isoformat(),
            end_date=end.isoformat(),
            count=len(rows),
            data=rows,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except RuntimeError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc
