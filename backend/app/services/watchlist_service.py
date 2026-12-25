"""Authenticated personal stock watchlist persistence and market freshness projection."""

import datetime
from typing import Dict, List, Optional, Tuple
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from backend.app.api.routes.market_data import _evaluate_market_freshness
from backend.app.db import models
from backend.app.schemas.watchlist import WatchlistAddRequest, WatchlistItemResponse
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.stock_search import stock_search_service


class WatchlistValidationError(ValueError):
    """Raised when a watchlist target ticker or stock ID cannot be validated."""


class WatchlistService:
    """User-scoped stock watchlist service using stored market data only."""

    def resolve_validated_stock(self, db: Session, payload: WatchlistAddRequest) -> models.Stock:
        """
        Resolves either a stored stock_id or a validated NSE/BSE ticker + exchange.
        Never executes network calls, search history inserts, or research tasks.
        """
        if payload.stock_id is not None:
            stock = db.query(models.Stock).filter(models.Stock.id == payload.stock_id).first()
            if not stock:
                raise WatchlistValidationError(f"Validated stock with ID {payload.stock_id} was not found.")
            if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
                raise WatchlistValidationError("Market indices cannot be added to personal equity watchlists.")
            return stock

        if not payload.ticker or not payload.ticker.strip():
            raise WatchlistValidationError("Provide either stock_id or a validated NSE/BSE ticker.")

        ticker_clean = payload.ticker.strip().upper()
        exchange_clean = (payload.exchange or "NSE").strip().upper()
        if exchange_clean not in ("NSE", "BSE"):
            raise WatchlistValidationError("Exchange must be either NSE or BSE.")

        existing = (
            db.query(models.Stock)
            .filter(
                models.Stock.ticker == ticker_clean,
                models.Stock.exchange == exchange_clean,
            )
            .first()
        )
        if existing:
            return existing

        matched_symbol: Optional[Dict] = None
        for sym in stock_search_service._master_symbols:
            sym_ticker = str(sym.get("ticker", "")).strip().upper()
            sym_exchange = str(sym.get("exchange", "NSE")).strip().upper()
            if sym_ticker != ticker_clean:
                continue
            if sym_exchange == exchange_clean or (exchange_clean == "BSE" and sym.get("bse_code")):
                matched_symbol = sym
                break

        if not matched_symbol:
            raise WatchlistValidationError(
                f"Company '{ticker_clean}' ({exchange_clean}) was not found in the validated NSE/BSE universe."
            )

        bse_val = payload.bse_code or matched_symbol.get("bse_code")
        return stock_search_service.get_or_create_stock(
            db,
            ticker=ticker_clean,
            exchange=exchange_clean,
            bse_code=bse_val,
        )

    def _serialize_item(self, db: Session, row: models.WatchlistItem) -> WatchlistItemResponse:
        stock = row.stock or db.query(models.Stock).filter(models.Stock.id == row.stock_id).first()
        summary = market_data_collector.compute_summary(db, row.stock_id)

        latest_trading_date = summary.get("latest_trading_date")
        latest_retrieved_at = summary.get("retrieved_at")
        freshness = _evaluate_market_freshness(
            latest_trading_date=latest_trading_date,
            latest_retrieved_at=latest_retrieved_at,
            now_utc=datetime.datetime.now(datetime.timezone.utc),
        )

        return WatchlistItemResponse(
            id=row.id,
            user_id=row.user_id,
            stock_id=row.stock_id,
            ticker=stock.ticker if stock else "",
            company_name=stock.name if stock else "",
            exchange=stock.exchange if stock else "NSE",
            sector=stock.sector if stock else None,
            industry=stock.industry if stock else None,
            currency=stock.currency if stock and stock.currency else "INR",
            latest_price=summary.get("latest_price"),
            previous_close=summary.get("previous_close"),
            change=summary.get("change"),
            change_percent=summary.get("change_percent"),
            latest_trading_date=latest_trading_date,
            data_points_count=int(summary.get("data_points_count") or 0),
            freshness_status=freshness.get("freshness_status", "UNAVAILABLE"),
            freshness_note=freshness.get("freshness_note", "No stored market price data available."),
            is_stale=bool(freshness.get("is_stale", True)),
            created_at=row.created_at,
        )

    def list_items(self, db: Session, user_id: int) -> List[WatchlistItemResponse]:
        rows = (
            db.query(models.WatchlistItem)
            .options(joinedload(models.WatchlistItem.stock))
            .filter(models.WatchlistItem.user_id == user_id)
            .order_by(desc(models.WatchlistItem.created_at), desc(models.WatchlistItem.id))
            .all()
        )
        return [self._serialize_item(db, r) for r in rows]

    def add_item(
        self,
        db: Session,
        user_id: int,
        payload: WatchlistAddRequest,
    ) -> Tuple[WatchlistItemResponse, bool]:
        stock = self.resolve_validated_stock(db, payload)

        existing = (
            db.query(models.WatchlistItem)
            .options(joinedload(models.WatchlistItem.stock))
            .filter(
                models.WatchlistItem.user_id == user_id,
                models.WatchlistItem.stock_id == stock.id,
            )
            .first()
        )
        if existing:
            return self._serialize_item(db, existing), True

        entry = models.WatchlistItem(
            user_id=user_id,
            stock_id=stock.id,
        )
        try:
            db.add(entry)
            db.commit()
            db.refresh(entry)
            return self._serialize_item(db, entry), False
        except IntegrityError:
            db.rollback()
            concurrent = (
                db.query(models.WatchlistItem)
                .options(joinedload(models.WatchlistItem.stock))
                .filter(
                    models.WatchlistItem.user_id == user_id,
                    models.WatchlistItem.stock_id == stock.id,
                )
                .first()
            )
            if concurrent:
                return self._serialize_item(db, concurrent), True
            raise

    def remove_item(self, db: Session, user_id: int, stock_id: int) -> bool:
        deleted = (
            db.query(models.WatchlistItem)
            .filter(
                models.WatchlistItem.user_id == user_id,
                models.WatchlistItem.stock_id == stock_id,
            )
            .delete(synchronize_session=False)
        )
        db.commit()
        return deleted > 0


watchlist_service = WatchlistService()
