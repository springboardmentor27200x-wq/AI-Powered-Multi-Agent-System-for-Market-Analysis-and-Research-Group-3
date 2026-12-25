"""Watchlist request and response models."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.instruments import InstrumentDetail


class WatchlistCreateRequest(BaseModel):
    instrument_id: int = Field(gt=0)


class WatchlistItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    instrument: InstrumentDetail
    created_at: datetime


class WatchlistResponse(BaseModel):
    items: list[WatchlistItemOut]
