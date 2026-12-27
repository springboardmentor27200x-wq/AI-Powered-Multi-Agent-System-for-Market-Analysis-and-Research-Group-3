"""API router for user-scoped watchlist (saved_stocks) CRUD."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.db.persistence import add_saved_stock, list_saved_stocks, remove_saved_stock
from app.routers.auth import verify_jwt
from app.routers.search import resolve_yfinance_symbol

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class WatchlistAddRequest(BaseModel):
    ticker_symbol: str = Field(..., min_length=1, max_length=32)
    company_name: Optional[str] = Field(None, max_length=160)


@router.get("")
def get_watchlist(user: dict = Depends(verify_jwt)):
    """Returns the authenticated user's saved stocks."""
    items = list_saved_stocks(user_id=user.get("sub"), raw_token=user.get("_raw_token"))
    return {"items": items}


@router.post("", status_code=status.HTTP_201_CREATED)
def save_to_watchlist(req: WatchlistAddRequest, user: dict = Depends(verify_jwt)):
    """Saves an NSE stock into the authenticated user's watchlist."""
    resolved = resolve_yfinance_symbol(req.ticker_symbol)
    ticker = (resolved or {}).get("ticker_symbol") or req.ticker_symbol.strip().upper()
    company = req.company_name or (resolved or {}).get("company_name") or ticker
    saved = add_saved_stock(
        user_id=user.get("sub"),
        raw_token=user.get("_raw_token"),
        ticker_symbol=ticker,
        company_name=company,
    )
    if not saved:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save stock to watchlist.",
        )
    return {"item": saved}


@router.delete("/{ticker_symbol}")
def delete_from_watchlist(ticker_symbol: str, user: dict = Depends(verify_jwt)):
    """Removes a stock from the authenticated user's watchlist."""
    ok = remove_saved_stock(
        user_id=user.get("sub"),
        raw_token=user.get("_raw_token"),
        ticker_symbol=ticker_symbol,
    )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not remove stock from watchlist.",
        )
    return {"removed": ticker_symbol.strip().upper()}
