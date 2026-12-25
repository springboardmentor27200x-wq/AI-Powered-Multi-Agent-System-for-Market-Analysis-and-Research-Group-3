from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_current_user
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.schemas.watchlist import (
    WatchlistAddRequest,
    WatchlistAddResponse,
    WatchlistDeleteResponse,
    WatchlistListResponse,
)
from backend.app.services.watchlist_service import WatchlistValidationError, watchlist_service

router = APIRouter()


@router.get("", response_model=WatchlistListResponse, summary="Get Current User Watchlist")
def get_watchlist(
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = watchlist_service.list_items(db, current_user.id)
    return WatchlistListResponse(total_items=len(items), items=items)


@router.post("", response_model=WatchlistAddResponse, summary="Add Validated Stock to Watchlist")
def add_to_watchlist(
    payload: WatchlistAddRequest,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        item, already_existed = watchlist_service.add_item(db, current_user.id, payload)
        return WatchlistAddResponse(item=item, already_existed=already_existed)
    except WatchlistValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


@router.delete("/{stock_id}", response_model=WatchlistDeleteResponse, summary="Remove Stock from Watchlist")
def remove_from_watchlist(
    stock_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    removed = watchlist_service.remove_item(db, current_user.id, stock_id)
    return WatchlistDeleteResponse(
        status="REMOVED" if removed else "NOT_IN_WATCHLIST",
        stock_id=stock_id,
        removed=removed,
    )
