import datetime
from typing import Optional, List, Tuple
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import desc, func
from backend.app.db import models
from backend.app.schemas.search_history import SearchHistoryCreate, SearchHistoryResponse
from backend.app.core.logging import logger


class SearchHistoryService:
    def record_search(
        self,
        db: Session,
        payload: SearchHistoryCreate,
        user_id: Optional[int] = None
    ) -> models.SearchHistory:
        """
        Records an intentional search event idempotently by (user_id, search_action_id),
        with a short-window fallback deduplication guard when search_action_id is omitted.
        """
        query_clean = payload.search_query.strip()[:256]
        action_id = payload.search_action_id.strip()[:64] if payload.search_action_id and payload.search_action_id.strip() else None
        exch_norm = payload.exchange.strip().upper() if payload.exchange else None
        now = datetime.datetime.now(datetime.timezone.utc)

        # 1. Check idempotency if search_action_id is supplied
        if action_id:
            existing_q = db.query(models.SearchHistory).filter(
                models.SearchHistory.search_action_id == action_id
            )
            if user_id is not None:
                existing_q = existing_q.filter(models.SearchHistory.user_id == user_id)
            else:
                existing_q = existing_q.filter(models.SearchHistory.user_id.is_(None))
            existing = existing_q.first()
            if existing:
                return existing
        else:
            # 1b. Close nullable search_action_id retry bypass: deduplicate rapid identical retries within 5s
            window_cutoff = now - datetime.timedelta(seconds=5)
            recent_q = db.query(models.SearchHistory).filter(
                models.SearchHistory.search_action_id.is_(None),
                func.lower(models.SearchHistory.search_query) == query_clean.lower(),
                models.SearchHistory.status == payload.status,
                models.SearchHistory.searched_at >= window_cutoff,
            )
            if user_id is not None:
                recent_q = recent_q.filter(models.SearchHistory.user_id == user_id)
            else:
                recent_q = recent_q.filter(
                    models.SearchHistory.user_id.is_(None),
                    models.SearchHistory.session_id == (payload.session_id or "anon").strip()[:36],
                )
            if exch_norm is None:
                recent_q = recent_q.filter(models.SearchHistory.exchange.is_(None))
            else:
                recent_q = recent_q.filter(models.SearchHistory.exchange == exch_norm)
            recent_dup = recent_q.order_by(desc(models.SearchHistory.searched_at)).first()
            if recent_dup:
                return recent_dup

        entry = models.SearchHistory(
            session_id=(payload.session_id or f"user-{user_id or 'anon'}").strip()[:36],
            user_id=user_id,
            search_action_id=action_id,
            search_query=query_clean,
            exchange=exch_norm,
            result_count=payload.result_count,
            status=payload.status,
            stock_id=payload.stock_id,
            searched_at=now
        )
        try:
            db.add(entry)
            db.commit()
            db.refresh(entry)
            logger.info(f"Recorded search event ID={entry.id} query='{entry.search_query}' user_id={user_id}")
            return entry
        except IntegrityError:
            db.rollback()
            if action_id:
                existing_q = db.query(models.SearchHistory).filter(
                    models.SearchHistory.search_action_id == action_id
                )
                if user_id is not None:
                    existing_q = existing_q.filter(models.SearchHistory.user_id == user_id)
                existing = existing_q.first()
                if existing:
                    return existing
            raise

    def get_history(
        self,
        db: Session,
        session_id: Optional[str] = None,
        user_id: Optional[int] = None,
        limit: int = 20,
        offset: int = 0,
        company_filter: Optional[str] = None,
        date_from: Optional[datetime.date] = None,
        date_to: Optional[datetime.date] = None
    ) -> Tuple[List[SearchHistoryResponse], int]:
        """Retrieves paginated, filtered search history scoped to user_id or session_id."""
        query = (
            db.query(models.SearchHistory, models.Stock)
            .outerjoin(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
        )

        if user_id is not None:
            query = query.filter(models.SearchHistory.user_id == user_id)
        elif session_id:
            query = query.filter(models.SearchHistory.session_id == session_id.strip())

        if company_filter and company_filter.strip():
            f = f"%{company_filter.strip().upper()}%"
            query = query.filter(
                (models.SearchHistory.search_query.ilike(f))
                | (models.Stock.ticker.ilike(f))
                | (models.Stock.name.ilike(f))
            )

        if date_from:
            query = query.filter(func.date(models.SearchHistory.searched_at) >= date_from)
        if date_to:
            query = query.filter(func.date(models.SearchHistory.searched_at) <= date_to)

        total_count = query.count()

        results = (
            query.order_by(desc(models.SearchHistory.searched_at))
            .offset(offset)
            .limit(limit)
            .all()
        )

        items: List[SearchHistoryResponse] = []
        for h, s in results:
            items.append(
                SearchHistoryResponse(
                    id=h.id,
                    session_id=h.session_id,
                    search_query=h.search_query,
                    stock_id=h.stock_id,
                    stock_ticker=s.ticker if s else None,
                    stock_name=s.name if s else None,
                    exchange=h.exchange or (s.exchange if s else None),
                    result_count=h.result_count,
                    status=h.status,
                    searched_at=h.searched_at,
                    selected_at=h.selected_at
                )
            )

        return items, total_count

    def record_selection(
        self,
        db: Session,
        history_id: Optional[int],
        stock_id: int,
        session_id: Optional[str] = None,
        user_id: Optional[int] = None,
        search_action_id: Optional[str] = None,
        allow_create_direct: bool = False
    ) -> Optional[models.SearchHistory]:
        """
        Associates a selected company with its corresponding existing search record.
        Never mutates unrelated queries and never inserts artificial rows on workspace restoration or quick-select
        unless explicitly requested via allow_create_direct=True.
        """
        stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
        if not stock:
            logger.warning(f"Cannot associate selection: Stock ID {stock_id} not found")
            return None

        entry = None
        action_id = search_action_id.strip()[:64] if search_action_id and search_action_id.strip() else None

        # 1. Exact lookup by history_id scoped strictly to owner
        if history_id:
            q = db.query(models.SearchHistory).filter(models.SearchHistory.id == history_id)
            if user_id is not None:
                q = q.filter(models.SearchHistory.user_id == user_id)
            elif session_id:
                q = q.filter(models.SearchHistory.session_id == session_id.strip())
            entry = q.first()

        # 2. Fallback lookup by search_action_id scoped strictly to owner
        if not entry and action_id:
            q = db.query(models.SearchHistory).filter(models.SearchHistory.search_action_id == action_id)
            if user_id is not None:
                q = q.filter(models.SearchHistory.user_id == user_id)
            elif session_id:
                q = q.filter(models.SearchHistory.session_id == session_id.strip())
            entry = q.first()

        # 3. Safe fallback ONLY when explicit direct selection endpoint is called and query matches the stock
        if not entry and allow_create_direct:
            q = db.query(models.SearchHistory).filter(models.SearchHistory.status == "FOUND")
            if user_id is not None:
                q = q.filter(models.SearchHistory.user_id == user_id)
            elif session_id:
                q = q.filter(models.SearchHistory.session_id == session_id.strip())
            candidates = q.order_by(desc(models.SearchHistory.searched_at)).limit(5).all()
            ticker_lower = stock.ticker.lower()
            name_lower = stock.name.lower()
            for cand in candidates:
                cq = (cand.search_query or "").strip().lower()
                if cq and (cq in ticker_lower or ticker_lower in cq or cq in name_lower):
                    entry = cand
                    break

        now = datetime.datetime.now(datetime.timezone.utc)
        if entry:
            # Idempotent update if already selected for this exact stock
            if entry.status == "SELECTED" and entry.stock_id == stock.id:
                return entry
            entry.stock_id = stock.id
            entry.exchange = stock.exchange or entry.exchange
            entry.status = "SELECTED"
            entry.selected_at = now
            if user_id is not None and entry.user_id is None:
                entry.user_id = user_id
            db.commit()
            db.refresh(entry)
            logger.info(f"Updated search history ID={entry.id} -> SELECTED ({stock.ticker}) user_id={user_id}")
            return entry

        if allow_create_direct:
            new_entry = models.SearchHistory(
                session_id=(session_id or f"user-{user_id or 'anon'}").strip()[:36],
                user_id=user_id,
                search_action_id=action_id,
                search_query=stock.ticker,
                exchange=stock.exchange,
                result_count=1,
                status="SELECTED",
                stock_id=stock.id,
                searched_at=now,
                selected_at=now
            )
            db.add(new_entry)
            db.commit()
            db.refresh(new_entry)
            return new_entry

        return None

    def delete_history_item(
        self,
        db: Session,
        history_id: int,
        session_id: Optional[str] = None,
        user_id: Optional[int] = None
    ) -> bool:
        """Deletes a history item strictly owned by the user/session."""
        q = db.query(models.SearchHistory).filter(models.SearchHistory.id == history_id)
        if user_id is not None:
            q = q.filter(models.SearchHistory.user_id == user_id)
        elif session_id:
            q = q.filter(models.SearchHistory.session_id == session_id.strip())
        entry = q.first()
        if not entry:
            return False
        db.delete(entry)
        db.commit()
        logger.info(f"Deleted search history entry ID={history_id}")
        return True

    def record_workspace_selection(
        self,
        db: Session,
        stock_id: int,
        user_id: Optional[int] = None,
        source_surface: str = "WORKSPACE_SWITCH",
        action_id: Optional[str] = None,
    ) -> models.WorkspaceSelectionEvent:
        """
        Records Quick Select, Research History reopen, or direct workspace switches separately
        without misrepresenting them as typed SearchHistory rows.
        """
        now = datetime.datetime.now(datetime.timezone.utc)
        surface = (source_surface or "WORKSPACE_SWITCH").strip().upper()[:32]
        act_clean = action_id.strip()[:64] if action_id and action_id.strip() else None

        window_cutoff = now - datetime.timedelta(seconds=5)
        dup_q = db.query(models.WorkspaceSelectionEvent).filter(
            models.WorkspaceSelectionEvent.stock_id == stock_id,
            models.WorkspaceSelectionEvent.source_surface == surface,
            models.WorkspaceSelectionEvent.selected_at >= window_cutoff,
        )
        if user_id is not None:
            dup_q = dup_q.filter(models.WorkspaceSelectionEvent.user_id == user_id)
        else:
            dup_q = dup_q.filter(models.WorkspaceSelectionEvent.user_id.is_(None))
        existing = dup_q.order_by(desc(models.WorkspaceSelectionEvent.selected_at)).first()
        if existing:
            return existing

        ev = models.WorkspaceSelectionEvent(
            user_id=user_id,
            stock_id=stock_id,
            source_surface=surface,
            action_id=act_clean,
            selected_at=now,
        )
        db.add(ev)
        db.commit()
        db.refresh(ev)
        return ev


search_history_service = SearchHistoryService()
