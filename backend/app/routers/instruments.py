"""Instrument search and historical price endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_db
from app.deps import get_current_user
from app.errors import AppError
from app.models import Instrument, Market, Period, User
from app.schemas.agents import ResearchBrief, TechnicalResult
from app.schemas.instruments import (
    InstrumentDetail,
    InstrumentSearchResponse,
    InstrumentSummary,
    PriceSeriesOut,
    SectorPeersResponse,
)
from app.services.catalog import search
from app.services.ingestion import get_price_series
from app.services.rate_limit import limit_market_request
from app.services.research import build_brief
from app.services.technical import analyze

router = APIRouter(prefix="/instruments", tags=["instruments"])


@router.get(
    "/search",
    response_model=InstrumentSearchResponse,
    summary="Search instruments by symbol or company name",
)
def search_instruments(
    q: str = Query(min_length=1, max_length=64),
    market: Market | None = None,
    limit: int = Query(default=10, ge=1, le=25),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(get_current_user),
) -> InstrumentSearchResponse:
    term = q.strip()
    if not term or "\x00" in term:
        raise AppError(422, "validation_error", "Enter a valid company name or stock symbol.")

    return search(db, settings, term, market, user.market_pref, limit, user.id)


def get_instrument(instrument_id: int, db: Session) -> Instrument:
    instrument = db.get(Instrument, instrument_id)
    if instrument is None or not instrument.is_active:
        raise AppError(404, "instrument_not_found", "Instrument not found.")
    return instrument


@router.get(
    "/{instrument_id}",
    response_model=InstrumentDetail,
    summary="Instrument details",
)
def instrument_detail(
    instrument_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> Instrument:
    return get_instrument(instrument_id, db)


@router.get(
    "/{instrument_id}/sector-peers",
    response_model=SectorPeersResponse,
    summary="Active instruments in the same GICS sector",
)
def sector_peers(
    instrument_id: int,
    db: Session = Depends(get_db),
    _user: User = Depends(get_current_user),
) -> SectorPeersResponse:
    instrument = get_instrument(instrument_id, db)
    if instrument.sector:
        same_market_first = case((Instrument.market == instrument.market, 0), else_=1)
        peers = db.scalars(
            select(Instrument)
            .where(
                Instrument.sector == instrument.sector,
                Instrument.id != instrument.id,
                Instrument.is_active.is_(True),
            )
            .order_by(same_market_first, Instrument.symbol)
        ).all()
    else:
        peers = []
    return SectorPeersResponse(
        instrument_id=instrument.id,
        sector=instrument.sector,
        peers=[InstrumentDetail.model_validate(peer) for peer in peers],
    )


@router.get(
    "/{instrument_id}/prices",
    response_model=PriceSeriesOut,
    summary="Validated daily OHLCV for the requested period",
)
def get_prices(
    instrument_id: int,
    period: Period = Period.Y2,
    refresh: bool = False,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(get_current_user),
) -> PriceSeriesOut:
    limit_market_request(db, _user.id, settings)
    instrument = get_instrument(instrument_id, db)
    return get_price_series(
        db, instrument, period, settings=settings, refresh=refresh
    )


@router.get("/{instrument_id}/indicators", summary="Daily adjusted-close technical analysis")
def get_indicators(
    instrument_id: int,
    period: Period = Period.Y2,
    refresh: bool = False,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(get_current_user),
) -> TechnicalResult:
    limit_market_request(db, _user.id, settings)
    return analyze(db, get_instrument(instrument_id, db), period, settings, refresh)


@router.post("/{instrument_id}/research", summary="Run the four analyses for a stock")
def run_research(
    instrument_id: int,
    period: Period = Period.Y2,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _user: User = Depends(get_current_user),
) -> ResearchBrief:
    limit_market_request(db, _user.id, settings, brief=True)
    return build_brief(db, get_instrument(instrument_id, db), period, settings)


__all__ = ["router", "InstrumentSummary"]
