"""Background scheduler for periodic refresh of active stock data.

Multi-user safe refresh policy:
- Refreshes are coordinated by stock_id without maintaining a single global active user selection.
- Tracks recently selected companies across active users and refreshes shared market/news data safely.
- Never mutates user selection state.
"""

import asyncio
import datetime
import time
from threading import Lock
from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db.session import SessionLocal, verify_database_schema
from backend.app.db import models
from backend.app.services.data_service import data_service
from backend.app.services.db_health_service import compute_global_source_count
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.news_collector import news_collector
from backend.app.services.financial_statement_collector import financial_statement_collector


class HybridScheduler:
    """Manages periodic asynchronous background refreshes coordinated per company ID."""

    def __init__(self):
        self._recent_stocks: Dict[int, float] = {}
        self._registry_lock = Lock()
        self._task: Optional[asyncio.Task] = None
        self._is_running: bool = False

    def touch_stock(self, stock_id: int) -> None:
        """Registers a stock as recently active for shared background market/news refresh."""
        with self._registry_lock:
            self._recent_stocks[stock_id] = time.monotonic()

    def get_tracked_stock_ids(self, db: Optional[Session] = None) -> List[int]:
        """Collects distinct stock IDs from recent activity and authenticated user selections."""
        cutoff = time.monotonic() - 1800  # 30 minutes active window
        with self._registry_lock:
            self._recent_stocks = {sid: ts for sid, ts in self._recent_stocks.items() if ts >= cutoff}
            tracked = set(self._recent_stocks.keys())

        if db is not None:
            rows = (
                db.query(models.User.last_selected_stock_id)
                .filter(
                    models.User.is_active.is_(True),
                    models.User.last_selected_stock_id.isnot(None)
                )
                .distinct()
                .all()
            )
            for (sid,) in rows:
                if sid:
                    tracked.add(sid)

        return sorted(tracked)

    async def start(self):
        """Start the background periodic refresh loop only when configuration and schema revision are valid."""
        if not settings.SCHEDULER_ENABLED:
            logger.info("HybridScheduler is disabled in configuration.")
            return

        if not settings.TESTING:
            schema_status = verify_database_schema()
            if not schema_status.get("compatible"):
                logger.error(
                    f"HybridScheduler refused to start on incompatible schema [{schema_status.get('status_code')}]: "
                    f"{schema_status.get('reason')}"
                )
                return

        if self._is_running:
            return

        self._is_running = True
        self._task = asyncio.create_task(self._refresh_loop())
        logger.info(f"HybridScheduler started with interval {settings.SCHEDULER_INTERVAL_SECONDS}s")

    async def stop(self):
        """Gracefully stop the background scheduler."""
        self._is_running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("HybridScheduler stopped.")

    async def _refresh_loop(self):
        """Main periodic refresh loop."""
        while self._is_running:
            try:
                await asyncio.sleep(settings.SCHEDULER_INTERVAL_SECONDS)
                if not self._is_running:
                    break

                await asyncio.to_thread(self._execute_all_tracked_refreshes)

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in HybridScheduler refresh loop: {e}")

    def _execute_all_tracked_refreshes(self):
        db: Session = SessionLocal()
        try:
            stock_ids = self.get_tracked_stock_ids(db=db)
        finally:
            db.close()

        for stock_id in stock_ids:
            if not self._is_running:
                break
            self._execute_periodic_refresh(stock_id)

    def _execute_periodic_refresh(self, stock_id: int):
        """Synchronous refresh execution coordinated safely via per-stock locking with zero open HTTP transactions."""
        db: Session = SessionLocal()
        job = None
        try:
            with data_service._get_stock_lock(stock_id):
                stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
                if not stock:
                    return

                logger.info(f"HybridScheduler: running periodic refresh for {stock.ticker} ({stock.name})")

                now = datetime.datetime.now(datetime.timezone.utc)
                job = models.IngestionJob(
                    job_type="PERIODIC_REFRESH",
                    stock_id=stock.id,
                    status="RUNNING",
                    started_at=now
                )
                db.add(job)
                db.commit()
                db.refresh(job)

                # Release read transaction before executing HTTP collectors
                if not (db.new or db.dirty or db.deleted) and db.in_transaction():
                    db.rollback()

                total_ingested = 0
                total_skipped = 0
                details: List[str] = []
                errors: List[str] = []

                # 1. Market Data (1mo)
                if getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True):
                    try:
                        m_res = market_data_collector.collect_and_store(db, stock, period="1mo")
                        total_ingested += m_res.get("records_ingested", 0)
                        total_skipped += m_res.get("records_skipped", 0)
                        details.append(f"Prices: +{m_res.get('records_ingested', 0)}")
                        g_cnt = compute_global_source_count(db, "yfinance_ohlcv")
                        s_stat, s_err = data_service._derive_source_status(m_res, g_cnt)
                        if s_stat in ("FAILED", "DEGRADED"):
                            errors.append(f"Prices({s_stat}): {s_err}")
                        data_service.record_or_update_data_source(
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
                    except Exception as m_exc:
                        db.rollback()
                        errors.append(f"Prices error: {type(m_exc).__name__}")
                else:
                    details.append("Prices: SKIPPED(Disabled)")

                # 2. Financial News
                if getattr(settings, "NEWS_PROVIDER_ENABLED", True):
                    try:
                        n_res = news_collector.collect_and_store(db, stock)
                        total_ingested += n_res.get("records_ingested", 0)
                        total_skipped += n_res.get("records_skipped", 0)
                        details.append(f"News: +{n_res.get('records_ingested', 0)}")
                        g_cnt = compute_global_source_count(db, "google_news_rss")
                        s_stat, s_err = data_service._derive_source_status(n_res, g_cnt)
                        if s_stat in ("FAILED", "DEGRADED"):
                            errors.append(f"News({s_stat}): {s_err}")
                        data_service.record_or_update_data_source(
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
                    except Exception as n_exc:
                        db.rollback()
                        errors.append(f"News error: {type(n_exc).__name__}")
                else:
                    details.append("News: SKIPPED(Disabled)")

                # 3. Low-frequency Financial Statement refresh (if missing or > 24h old)
                try:
                    latest_fm = (
                        db.query(models.FinancialMetric.retrieved_at)
                        .filter(models.FinancialMetric.stock_id == stock.id)
                        .order_by(models.FinancialMetric.retrieved_at.desc())
                        .first()
                    )
                    should_check_fin = latest_fm is None
                    if latest_fm and latest_fm[0]:
                        ts_fm = latest_fm[0] if latest_fm[0].tzinfo else latest_fm[0].replace(tzinfo=datetime.timezone.utc)
                        if (now - ts_fm).total_seconds() >= 86400:
                            should_check_fin = True
                    if should_check_fin and getattr(settings, "MARKET_DATA_PROVIDER_ENABLED", True):
                        f_res = financial_statement_collector.collect_and_store(db, stock)
                        total_ingested += f_res.get("records_ingested", 0)
                        total_skipped += f_res.get("records_skipped", 0)
                        details.append(f"Financials: +{f_res.get('records_ingested', 0)}")
                        g_cnt = compute_global_source_count(db, "financial_statements")
                        s_stat, s_err = data_service._derive_source_status(f_res, g_cnt)
                        if s_stat in ("FAILED", "DEGRADED"):
                            errors.append(f"Financials({s_stat}): {s_err}")
                        data_service.record_or_update_data_source(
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
                except Exception as f_exc:
                    db.rollback()
                    errors.append(f"Financials error: {type(f_exc).__name__}")

                job_ref = db.query(models.IngestionJob).filter(models.IngestionJob.id == job.id).first()
                if job_ref:
                    if errors and total_ingested == 0 and not details:
                        job_ref.status = "FAILED"
                    elif errors:
                        job_ref.status = "PARTIAL"
                    else:
                        job_ref.status = "COMPLETED"
                    job_ref.records_ingested = total_ingested
                    job_ref.records_skipped = total_skipped
                    job_ref.error_details = " | ".join(details + errors)
                    job_ref.completed_at = datetime.datetime.now(datetime.timezone.utc)
                    db.commit()
                    logger.info(f"HybridScheduler finished refresh for {stock.ticker} [{job_ref.status}]: {job_ref.error_details}")

        except Exception as e:
            db.rollback()
            logger.error(f"HybridScheduler failed for stock_id {stock_id}: {type(e).__name__}")
            if job and job.id:
                job_ref = db.query(models.IngestionJob).filter(models.IngestionJob.id == job.id).first()
                if job_ref:
                    job_ref.status = "FAILED"
                    job_ref.error_details = f"Scheduled refresh failed ({type(e).__name__})."
                    job_ref.completed_at = datetime.datetime.now(datetime.timezone.utc)
                    db.commit()
        finally:
            db.close()


scheduler = HybridScheduler()
