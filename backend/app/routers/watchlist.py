"""User-scoped watchlist endpoints."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.errors import AppError
from app.models import Instrument, SavedStock, User
from app.schemas.instruments import InstrumentDetail
from app.schemas.watchlist import WatchlistCreateRequest, WatchlistItemOut, WatchlistResponse

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


def _watchlist_item(saved: SavedStock, instrument: Instrument) -> WatchlistItemOut:
    return WatchlistItemOut(
        id=saved.id,
        instrument=InstrumentDetail.model_validate(instrument),
        created_at=saved.created_at,
    )


@router.get(
    "",
    response_model=WatchlistResponse,
    summary="List saved stocks in the current user's watchlist",
)
def list_watchlist(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WatchlistResponse:
    rows = db.execute(
        select(SavedStock, Instrument)
        .join(Instrument, SavedStock.instrument_id == Instrument.id)
        .where(SavedStock.user_id == user.id)
        .order_by(SavedStock.created_at.desc(), SavedStock.id.desc())
    ).all()
    return WatchlistResponse(
        items=[_watchlist_item(saved, instrument) for saved, instrument in rows]
    )


@router.post(
    "",
    response_model=WatchlistItemOut,
    status_code=status.HTTP_201_CREATED,
    summary="Save an instrument to the current user's watchlist",
)
def add_to_watchlist(
    body: WatchlistCreateRequest,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> WatchlistItemOut:
    instrument = db.get(Instrument, body.instrument_id)
    if instrument is None or not instrument.is_active:
        raise AppError(404, "instrument_not_found", "Instrument not found.")

    existing = db.scalar(
        select(SavedStock).where(
            SavedStock.user_id == user.id,
            SavedStock.instrument_id == instrument.id,
        )
    )
    if existing is not None:
        response.status_code = status.HTTP_200_OK
        return _watchlist_item(existing, instrument)

    saved = SavedStock(user_id=user.id, instrument_id=instrument.id)
    db.add(saved)
    try:
        db.commit()
        db.refresh(saved)
    except IntegrityError:
        db.rollback()
        existing = db.scalar(
            select(SavedStock).where(
                SavedStock.user_id == user.id,
                SavedStock.instrument_id == instrument.id,
            )
        )
        if existing is None:
            raise
        response.status_code = status.HTTP_200_OK
        return _watchlist_item(existing, instrument)

    response.status_code = status.HTTP_201_CREATED
    return _watchlist_item(saved, instrument)


@router.delete(
    "/{instrument_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an instrument from the current user's watchlist",
)
def remove_from_watchlist(
    instrument_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    saved = db.scalar(
        select(SavedStock).where(
            SavedStock.user_id == user.id,
            SavedStock.instrument_id == instrument_id,
        )
    )
    if saved is None:
        raise AppError(404, "watchlist_item_not_found", "Watchlist stock not found.")
    db.delete(saved)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
