from concurrent.futures import ThreadPoolExecutor
import datetime
import math
from threading import BoundedSemaphore, Lock
import time
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session
from backend.app.core.logging import logger
from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.services.auth_service import SlidingWindowRateLimiter
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.document_collector import document_collector
from backend.app.services.news_collector import news_collector
from backend.app.services.financial_statement_collector import financial_statement_collector
from backend.app.services.db_health_service import compute_global_source_count


class RefreshCooldownError(Exception):
    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(f"Refresh cooldown active. Retry in {self.retry_after_seconds}s.")


class RefreshInProgressError(Exception):
    def __init__(self, stock_id: int):
        self.stock_id = stock_id
        super().__init__("A manual refresh for this company is already in progress.")


class RefreshRateLimitError(Exception):
    def __init__(self, retry_after_seconds: int):
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__(f"Too many refresh requests. Please wait {self.retry_after_seconds}s.")


class RefreshConcurrencyError(Exception):
    def __init__(self, retry_after_seconds: int = 10):
        self.retry_after_seconds = max(1, int(retry_after_seconds))
        super().__init__("Refresh worker capacity is temporarily busy. Please retry shortly.")


class DataService:
    """
    Hybrid data collection orchestrator.
    Coordinates on-demand collection, manual refresh, source status tracking,
    and ingestion job auditing.
    """

    def __init__(self):
        self._locks_guard = Lock()
        self._stock_locks: Dict[int, Lock] = {}
        self._refresh_state_guard = Lock()
        self._active_manual_refreshes: set[int] = set()
        self._last_manual_refresh_at: Dict[int, float] = {}
        self._user_refresh_limiter = SlidingWindowRateLimiter()
        self._refresh_semaphore_capacity = int(getattr(settings, "MANUAL_REFRESH_MAX_CONCURRENCY", 3) or 3)
        self._refresh_semaphore = BoundedSemaphore(self._refresh_semaphore_capacity)

    def reset_refresh_controls(self) -> None:
        """Clears in-process cooldown, in-flight, and abuse tracking state (for isolated tests)."""
        with self._refresh_state_guard:
            self._active_manual_refreshes.clear()
            self._last_manual_refresh_at.clear()
            self._refresh_semaphore_capacity = int(getattr(settings, "MANUAL_REFRESH_MAX_CONCURRENCY", 3) or 3)
            self._refresh_semaphore = BoundedSemaphore(self._refresh_semaphore_capacity)
        self._user_refresh_limiter.reset_all()

    def _get_stock_lock(self, stock_id: int) -> Lock:
        with self._locks_guard:
            if stock_id not in self._stock_locks:
                self._stock_locks[stock_id] = Lock()
            return self._stock_locks[stock_id]

    def record_or_update_data_source(
        self,
        db: Session,
        name: str,
        category: str,
        status: str,
        record_count: int,
        error_message: Optional[str] = None,
        latest_ingestion_records: Optional[int] = None,
        stock_id: Optional[int] = None,
        stock_record_count: Optional[int] = None,
    ) -> models.DataSource:
        """
        Records global source statistics cleanly without overwriting global totals with a single company's count.
        Tracks per-stock count, latest ingestion count, and distinct success vs failure retrieval timestamps.
        """
        global_count = compute_global_source_count(db, name)
        effective_global = max(global_count, int(record_count or 0)) if global_count == 0 and stock_id is None else (
            global_count if compute_global_source_count(db, name) >= 0 else int(record_count or 0)
        )
        # Keep authoritative global DB count when source belongs to known table
        if name in (
            "yfinance_ohlcv",
            "google_news_rss",
            "official_ir_documents",
            "bse_nse_announcements",
            "financial_statements",
        ):
            effective_global = global_count

        ds = db.query(models.DataSource).filter(models.DataSource.name == name).first()
        now = datetime.datetime.now(datetime.timezone.utc)
        is_failure = status in ("FAILED", "UNAVAILABLE")
        is_degraded = status in ("DEGRADED", "PARTIAL")

        if not ds:
            ds = models.DataSource(
                name=name,
                category=category,
                status=status,
                last_successful_retrieval=now if status in ("AVAILABLE", "PARTIAL") else None,
                last_failed_retrieval=now if (is_failure or is_degraded) else None,
                record_count=effective_global,
                latest_ingestion_records=latest_ingestion_records,
                last_stock_id=stock_id,
                last_stock_record_count=stock_record_count if stock_record_count is not None else record_count,
                error_message=error_message,
                updated_at=now
            )
            db.add(ds)
        else:
            ds.status = status
            ds.record_count = effective_global
            ds.latest_ingestion_records = latest_ingestion_records
            if stock_id is not None:
                ds.last_stock_id = stock_id
            ds.last_stock_record_count = stock_record_count if stock_record_count is not None else record_count
            ds.updated_at = now
            if status in ("AVAILABLE", "PARTIAL"):
                ds.last_successful_retrieval = now
                if status == "AVAILABLE":
                    ds.error_message = None
                elif error_message:
                    ds.error_message = error_message
            if is_failure or is_degraded:
                ds.last_failed_retrieval = now
                if error_message:
                    ds.error_message = error_message
        db.commit()
        db.refresh(ds)
        return ds

    @staticmethod
    def _derive_source_status(collector_res: Dict[str, Any], global_count: int) -> Tuple[str, Optional[str]]:
        raw_status = str(collector_res.get("status") or "UNKNOWN").upper()
        err = collector_res.get("error") or "; ".join(collector_res.get("validation_issues") or []) or "; ".join(collector_res.get("adapter_errors") or [])
        if raw_status == "FAILED":
            if global_count > 0:
                return "DEGRADED", err or "Upstream collection failed; serving last-known-good database records."
            return "FAILED", err or "Upstream collection failed with zero stored records."
        if raw_status == "PARTIAL":
            return "PARTIAL", err or None
        if raw_status in ("EMPTY", "NO_DOCUMENTS") and collector_res.get("total_records", 0) == 0:
            return ("DEGRADED" if global_count > 0 else "UNAVAILABLE"), err or "No records retrieved from provider."
        return "AVAILABLE", None

    def ensure_stock_data_available(
        self,
        db: Session,
        stock: models.Stock,
        period: str = "1y",
        force_refresh: bool = False,
        include_documents: bool = True,
        parallel_collect: bool = True,
    ) -> Dict[str, Any]:
        """
        On-demand hybrid collection:
        Checks if market prices, documents, and news exist for this stock.
        If missing or stale, triggers collection under a per-company lock.
        """
        with self._get_stock_lock(stock.id):
            return self._ensure_stock_data_locked(
                db,
                stock,
                period=period,
                force_refresh=force_refresh,
                include_documents=include_documents,
                parallel_collect=parallel_collect,
            )

    def _ensure_stock_data_locked(
        self,
        db: Session,
        stock: models.Stock,
        period: str = "1y",
        force_refresh: bool = False,
        include_documents: bool = True,
        parallel_collect: bool = True,
    ) -> Dict[str, Any]:
        now = datetime.datetime.now(datetime.timezone.utc)
        results: Dict[str, Any] = {}
        freshness_warnings: List[str] = []

        # Release idle DB read transaction before external HTTP calls
        if not (db.new or db.dirty or db.deleted) and db.in_transaction():
            db.rollback()

        # 1. Market Data (check count, cache expiry, AND requested historical period horizon coverage)
        period_norm = (period or "1y").strip().lower()
        horizon_days_map = {
            "1mo": 31,
            "3mo": 92,
            "6mo": 184,
            "1y": 366,
            "2y": 732,
            "5y": 1827,
            "max": 3650,
        }
        req_days = horizon_days_map.get(period_norm, 366)

        price_count = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == stock.id)
            .count()
        )
        should_fetch_prices = force_refresh or price_count == 0
        if not should_fetch_prices:
            latest_price_rec = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == stock.id)
                .order_by(models.MarketPrice.retrieved_at.desc())
                .first()
            )
            if latest_price_rec and (now - latest_price_rec.retrieved_at).total_seconds() > (settings.DATA_CACHE_EXPIRY_MINUTES * 60):
                should_fetch_prices = True

            # Trigger expansion backfill if user requested wider range (e.g. 2y/5y) than stored DB dates
            if not should_fetch_prices and req_days > 370:
                earliest_row = (
                    db.query(models.MarketPrice.date)
                    .filter(models.MarketPrice.stock_id == stock.id)
                    .order_by(models.MarketPrice.date.asc())
                    .first()
                )
                latest_date_row = (
                    db.query(models.MarketPrice.date)
                    .filter(models.MarketPrice.stock_id == stock.id)
                    .order_by(models.MarketPrice.date.desc())
                    .first()
                )
                if earliest_row and latest_date_row:
                    stored_span_days = (latest_date_row[0] - earliest_row[0]).days
                    if stored_span_days < (req_days - 45):
                        should_fetch_prices = True

        run_market = bool(should_fetch_prices and getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True))

        # Indices must never trigger corporate financial statement, filing, or company news collection
        is_equity = getattr(stock, "instrument_type", "EQUITY") == "EQUITY"

        news_count = 0
        run_news = False
        doc_count = 0
        run_docs = False
        fin_count = 0
        run_fin = False

        if is_equity:
            news_count = (
                db.query(models.FinancialNews)
                .filter(models.FinancialNews.stock_id == stock.id)
                .count()
            )
            should_fetch_news = force_refresh or news_count == 0
            if not should_fetch_news:
                latest_news_rec = (
                    db.query(models.FinancialNews)
                    .filter(models.FinancialNews.stock_id == stock.id)
                    .order_by(models.FinancialNews.retrieved_at.desc())
                    .first()
                )
                if latest_news_rec and (now - latest_news_rec.retrieved_at).total_seconds() > (settings.NEWS_CACHE_EXPIRY_MINUTES * 60):
                    should_fetch_news = True
            run_news = bool(should_fetch_news and getattr(settings, "NEWS_PROVIDER_ENABLED", True))

            if include_documents:
                doc_count = (
                    db.query(models.FinancialDocument)
                    .filter(models.FinancialDocument.stock_id == stock.id)
                    .count()
                )
                run_docs = bool((doc_count == 0 or force_refresh) and getattr(settings, "DOCUMENT_SCRAPER_ENABLED", True))

            fin_count = (
                db.query(models.FinancialMetric)
                .filter(models.FinancialMetric.stock_id == stock.id)
                .count()
            )
            run_fin = bool((fin_count == 0 or force_refresh) and getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True))

        collector_tasks: List[Tuple[str, Any]] = []
        if run_market:
            logger.info(f"On-demand collecting market data for {stock.ticker}")
            collector_tasks.append(("market_data", lambda s_db, s_obj: market_data_collector.collect_and_store(s_db, s_obj, period=period)))
        if run_news:
            logger.info(f"On-demand collecting news for {stock.ticker}")
            collector_tasks.append(("news", lambda s_db, s_obj: news_collector.collect_and_store(s_db, s_obj)))
        if run_docs:
            logger.info(f"On-demand collecting documents for {stock.ticker}")
            collector_tasks.append(("documents", lambda s_db, s_obj: document_collector.collect_and_store(s_db, s_obj)))
        if run_fin:
            logger.info(f"On-demand collecting financial metrics for {stock.ticker}")
            collector_tasks.append(("financial_metrics", lambda s_db, s_obj: financial_statement_collector.collect_and_store(s_db, s_obj)))

        raw_collected: Dict[str, Dict[str, Any]] = {}
        if parallel_collect and len(collector_tasks) > 1 and SessionLocal is not None:
            def _run_in_own_session(fn):
                w_db = SessionLocal()
                try:
                    w_stock = w_db.query(models.Stock).filter(models.Stock.id == stock.id).first() or stock
                    return fn(w_db, w_stock)
                finally:
                    w_db.close()

            with ThreadPoolExecutor(max_workers=len(collector_tasks), thread_name_prefix="ingest") as pool:
                future_map = {name: pool.submit(_run_in_own_session, fn) for name, fn in collector_tasks}
                for name, fut in future_map.items():
                    try:
                        raw_collected[name] = fut.result()
                    except Exception as exc:
                        logger.warning(f"Parallel collector {name} failed for {stock.ticker}: {exc}")
                        raw_collected[name] = {"status": "FAILED", "error": str(exc), "total_records": 0}
        else:
            for name, fn in collector_tasks:
                raw_collected[name] = fn(db, stock)

        if "market_data" in raw_collected:
            market_res = raw_collected["market_data"]
            results["market_data"] = market_res
            g_cnt = compute_global_source_count(db, "yfinance_ohlcv")
            src_status, src_err = self._derive_source_status(market_res, g_cnt)
            if src_err:
                freshness_warnings.append(f"Market Data ({src_status}): {src_err}")
            self.record_or_update_data_source(
                db,
                name="yfinance_ohlcv",
                category="MARKET_DATA",
                status=src_status,
                record_count=g_cnt,
                error_message=src_err,
                latest_ingestion_records=market_res.get("records_ingested", 0),
                stock_id=stock.id,
                stock_record_count=market_res.get("total_records", price_count),
            )

        if not is_equity:
            return results

        if "news" in raw_collected:
            news_res = raw_collected["news"]
            results["news"] = news_res
            g_cnt = compute_global_source_count(db, "google_news_rss")
            src_status, src_err = self._derive_source_status(news_res, g_cnt)
            if src_err:
                freshness_warnings.append(f"News Feed ({src_status}): {src_err}")
            self.record_or_update_data_source(
                db,
                name="google_news_rss",
                category="NEWS",
                status=src_status,
                record_count=g_cnt,
                error_message=src_err,
                latest_ingestion_records=news_res.get("records_ingested", 0),
                stock_id=stock.id,
                stock_record_count=news_res.get("total_records", news_count),
            )

        if "documents" in raw_collected:
            doc_res = raw_collected["documents"]
            results["documents"] = doc_res
            self._reconcile_document_sources(db, stock, doc_res)

        if "financial_metrics" in raw_collected:
            fin_res = raw_collected["financial_metrics"]
            results["financial_metrics"] = fin_res
            g_cnt = compute_global_source_count(db, "financial_statements")
            src_status, src_err = self._derive_source_status(fin_res, g_cnt)
            if src_err:
                freshness_warnings.append(f"Financial Statements ({src_status}): {src_err}")
            self.record_or_update_data_source(
                db,
                name="financial_statements",
                category="FINANCIAL_STATEMENTS",
                status=src_status,
                record_count=g_cnt,
                error_message=src_err,
                latest_ingestion_records=fin_res.get("records_ingested", 0),
                stock_id=stock.id,
                stock_record_count=fin_res.get("total_records", fin_count),
            )

        if freshness_warnings:
            results["freshness_warnings"] = freshness_warnings

        return results

    def _reconcile_document_sources(
        self,
        db: Session,
        stock: models.Stock,
        doc_res: Dict[str, Any],
    ) -> Optional[str]:
        """Synchronizes both official_ir_documents and bse_nse_announcements after document persistence (HARD-12)."""
        g_ir = compute_global_source_count(db, "official_ir_documents")
        src_status, src_err = self._derive_source_status(doc_res, g_ir)

        ir_stock_cnt = (
            db.query(models.FinancialDocument)
            .filter(
                models.FinancialDocument.stock_id == stock.id,
                ~models.FinancialDocument.source_name.ilike("%Corporate Announcements%"),
            )
            .count()
        )
        ex_stock_cnt = (
            db.query(models.FinancialDocument)
            .filter(
                models.FinancialDocument.stock_id == stock.id,
                models.FinancialDocument.source_name.ilike("%Corporate Announcements%"),
            )
            .count()
        )

        self.record_or_update_data_source(
            db,
            name="official_ir_documents",
            category="DOCUMENTS",
            status=src_status,
            record_count=g_ir,
            error_message=src_err,
            latest_ingestion_records=doc_res.get("records_ingested", 0),
            stock_id=stock.id,
            stock_record_count=ir_stock_cnt,
        )

        g_ex = compute_global_source_count(db, "bse_nse_announcements")
        ex_status = "RESTRICTED" if g_ex > 0 else ("FAILED" if str(doc_res.get("status") or "").upper() == "FAILED" else "RESTRICTED")
        ex_msg = "Exchange Corporate Disclosure Portals (session gated)"
        self.record_or_update_data_source(
            db,
            name="bse_nse_announcements",
            category="DOCUMENTS",
            status=ex_status,
            record_count=g_ex,
            error_message=ex_msg,
            latest_ingestion_records=ex_stock_cnt if doc_res.get("records_ingested", 0) > 0 else 0,
            stock_id=stock.id,
            stock_record_count=ex_stock_cnt,
        )
        return src_err if src_status in ("FAILED", "DEGRADED") else None

    def trigger_manual_refresh(
        self,
        db: Session,
        stock: models.Stock,
        refresh_market_data: bool = True,
        refresh_news: bool = True,
        refresh_documents: bool = False,
        refresh_financials: bool = True,
        period: str = "1y",
        user_id: Optional[int] = None,
        enforce_controls: bool = True,
    ) -> models.IngestionJob:
        """Executes a manual data refresh for the given stock with cooldown, deduplication, and concurrency bounds."""
        if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
            raise ValueError("Manual data refresh applies only to listed equities, not market indices.")

        if enforce_controls:
            if user_id is not None:
                user_key = f"manual_refresh_user:{user_id}"
                win_s = int(getattr(settings, "MANUAL_REFRESH_USER_WINDOW_SECONDS", 300) or 300)
                max_req = int(getattr(settings, "MANUAL_REFRESH_USER_MAX_PER_WINDOW", 10) or 10)
                if self._user_refresh_limiter.is_limited(user_key, max_attempts=max_req, window_seconds=win_s):
                    raise RefreshRateLimitError(retry_after_seconds=win_s)

            with self._refresh_state_guard:
                if stock.id in self._active_manual_refreshes:
                    raise RefreshInProgressError(stock.id)

                cooldown_s = float(getattr(settings, "MANUAL_REFRESH_COOLDOWN_SECONDS", 60) or 0)
                last_done = self._last_manual_refresh_at.get(stock.id)
                if cooldown_s > 0 and last_done is not None:
                    elapsed = time.monotonic() - last_done
                    if elapsed < cooldown_s:
                        raise RefreshCooldownError(math.ceil(cooldown_s - elapsed))

                sem_cap = int(getattr(settings, "MANUAL_REFRESH_MAX_CONCURRENCY", 3) or 3)
                if sem_cap != self._refresh_semaphore_capacity:
                    self._refresh_semaphore_capacity = sem_cap
                    self._refresh_semaphore = BoundedSemaphore(sem_cap)

                if not self._refresh_semaphore.acquire(blocking=False):
                    raise RefreshConcurrencyError(retry_after_seconds=10)

                self._active_manual_refreshes.add(stock.id)
                if user_id is not None:
                    self._user_refresh_limiter.record_attempt(
                        f"manual_refresh_user:{user_id}",
                        int(getattr(settings, "MANUAL_REFRESH_USER_WINDOW_SECONDS", 300) or 300),
                    )
        else:
            with self._refresh_state_guard:
                self._active_manual_refreshes.add(stock.id)

        try:
            with self._get_stock_lock(stock.id):
                return self._trigger_manual_refresh_locked(
                    db=db,
                    stock=stock,
                    refresh_market_data=refresh_market_data,
                    refresh_news=refresh_news,
                    refresh_documents=refresh_documents,
                    refresh_financials=refresh_financials,
                    period=period,
                )
        finally:
            with self._refresh_state_guard:
                self._active_manual_refreshes.discard(stock.id)
                self._last_manual_refresh_at[stock.id] = time.monotonic()
            if enforce_controls:
                try:
                    self._refresh_semaphore.release()
                except ValueError:
                    pass

    def _trigger_manual_refresh_locked(
        self,
        db: Session,
        stock: models.Stock,
        refresh_market_data: bool = True,
        refresh_news: bool = True,
        refresh_documents: bool = False,
        refresh_financials: bool = True,
        period: str = "1y"
    ) -> models.IngestionJob:
        now = datetime.datetime.now(datetime.timezone.utc)
        job = models.IngestionJob(
            job_type="MANUAL_REFRESH",
            stock_id=stock.id,
            status="RUNNING",
            started_at=now
        )
        db.add(job)
        db.commit()
        db.refresh(job)

        total_ingested = 0
        total_skipped = 0
        details = []
        partial_errors = []

        try:
            if refresh_market_data:
                m_res = market_data_collector.collect_and_store(db, stock, period=period)
                total_ingested += m_res.get("records_ingested", 0)
                total_skipped += m_res.get("records_skipped", 0)
                details.append(f"Market Data: {m_res.get('records_ingested', 0)} new, {m_res.get('records_skipped', 0)} skipped")
                g_cnt = compute_global_source_count(db, "yfinance_ohlcv")
                s_stat, s_err = self._derive_source_status(m_res, g_cnt)
                if s_stat in ("FAILED", "DEGRADED"):
                    partial_errors.append(f"Market Data: {s_err}")
                self.record_or_update_data_source(
                    db,
                    name="yfinance_ohlcv",
                    category="MARKET_DATA",
                    status=s_stat,
                    record_count=g_cnt,
                    error_message=s_err,
                    latest_ingestion_records=m_res.get("records_ingested", 0),
                    stock_id=stock.id,
                    stock_record_count=m_res.get("total_records", 0),
                )

            if refresh_news:
                n_res = news_collector.collect_and_store(db, stock)
                total_ingested += n_res.get("records_ingested", 0)
                total_skipped += n_res.get("records_skipped", 0)
                details.append(f"News: {n_res.get('records_ingested', 0)} new, {n_res.get('records_skipped', 0)} skipped")
                g_cnt = compute_global_source_count(db, "google_news_rss")
                s_stat, s_err = self._derive_source_status(n_res, g_cnt)
                if s_stat in ("FAILED", "DEGRADED"):
                    partial_errors.append(f"News: {s_err}")
                self.record_or_update_data_source(
                    db,
                    name="google_news_rss",
                    category="NEWS",
                    status=s_stat,
                    record_count=g_cnt,
                    error_message=s_err,
                    latest_ingestion_records=n_res.get("records_ingested", 0),
                    stock_id=stock.id,
                    stock_record_count=n_res.get("total_records", 0),
                )

            if refresh_documents:
                d_res = document_collector.collect_and_store(db, stock)
                total_ingested += d_res.get("records_ingested", 0)
                total_skipped += d_res.get("records_skipped", 0)
                details.append(f"Documents: {d_res.get('records_ingested', 0)} new, {d_res.get('records_skipped', 0)} skipped")
                doc_err = self._reconcile_document_sources(db, stock, d_res)
                if doc_err:
                    partial_errors.append(f"Documents: {doc_err}")

            if refresh_financials:
                f_res = financial_statement_collector.collect_and_store(db, stock)
                total_ingested += f_res.get("records_ingested", 0)
                total_skipped += f_res.get("records_skipped", 0)
                details.append(f"Financials: {f_res.get('records_ingested', 0)} new, {f_res.get('records_skipped', 0)} skipped")
                g_cnt = compute_global_source_count(db, "financial_statements")
                s_stat, s_err = self._derive_source_status(f_res, g_cnt)
                if s_stat in ("FAILED", "DEGRADED"):
                    partial_errors.append(f"Financials: {s_err}")
                self.record_or_update_data_source(
                    db,
                    name="financial_statements",
                    category="FINANCIAL_STATEMENTS",
                    status=s_stat,
                    record_count=g_cnt,
                    error_message=s_err,
                    latest_ingestion_records=f_res.get("records_ingested", 0),
                    stock_id=stock.id,
                    stock_record_count=f_res.get("total_records", 0),
                )

            if partial_errors:
                details.extend(partial_errors)
            job.status = "PARTIAL" if partial_errors else "COMPLETED"
            job.records_ingested = total_ingested
            job.records_skipped = total_skipped
            job.error_details = " | ".join(details)
            job.completed_at = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
            db.refresh(job)

        except Exception as e:
            db.rollback()
            logger.error(f"Error during manual refresh for {stock.ticker}: {type(e).__name__}")
            job.status = "FAILED"
            job.error_details = f"Manual refresh encountered an error ({type(e).__name__})."
            job.completed_at = datetime.datetime.now(datetime.timezone.utc)
            db.commit()
            db.refresh(job)

        return job


data_service = DataService()
