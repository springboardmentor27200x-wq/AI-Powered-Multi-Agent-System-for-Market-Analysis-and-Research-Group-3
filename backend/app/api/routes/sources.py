from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from backend.app.api.deps import require_admin
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.sources import DataSourcesListResponse, DataSourceResponse
from backend.app.services.db_health_service import (
    compute_global_source_count,
    compute_per_stock_source_counts,
)

router = APIRouter()


@router.get("", response_model=DataSourcesListResponse, summary="Admin: List Data Sources and Health Statuses")
def list_data_sources(
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    sources = db.query(models.DataSource).order_by(models.DataSource.name.asc()).all()

    if not sources:
        defaults = [
            ("yfinance_ohlcv", "MARKET_DATA", "AVAILABLE", "Yahoo Finance Indian Equities API"),
            ("google_news_rss", "NEWS", "AVAILABLE", "Google News Financial RSS Feed"),
            ("official_ir_documents", "DOCUMENTS", "AVAILABLE", "Official Corporate Investor Relations Archives"),
            ("bse_nse_announcements", "DOCUMENTS", "RESTRICTED", "Exchange Corporate Disclosure Portals (session gated)"),
            ("financial_statements", "FINANCIAL_STATEMENTS", "AVAILABLE", "Structured Consolidated Financial Statements"),
        ]
        import datetime
        now = datetime.datetime.now(datetime.timezone.utc)
        for name, cat, stat, err in defaults:
            g_cnt = compute_global_source_count(db, name)
            db_ds = models.DataSource(
                name=name,
                category=cat,
                status=stat,
                last_successful_retrieval=now if stat == "AVAILABLE" and g_cnt > 0 else None,
                record_count=g_cnt,
                error_message=err if stat != "AVAILABLE" else None,
                updated_at=now
            )
            db.add(db_ds)
        db.commit()
        sources = db.query(models.DataSource).order_by(models.DataSource.name.asc()).all()

    per_stock_map = compute_per_stock_source_counts(db)

    items = []
    for s in sources:
        global_actual = compute_global_source_count(db, s.name)
        items.append(
            DataSourceResponse(
                id=s.id,
                name=s.name,
                category=s.category,
                status=s.status,
                last_successful_retrieval=s.last_successful_retrieval,
                last_failed_retrieval=getattr(s, "last_failed_retrieval", None),
                record_count=global_actual if s.name in per_stock_map else s.record_count,
                global_stored_count=global_actual,
                latest_ingestion_records=getattr(s, "latest_ingestion_records", None),
                last_stock_id=getattr(s, "last_stock_id", None),
                last_stock_record_count=getattr(s, "last_stock_record_count", None),
                per_stock_counts=per_stock_map.get(s.name, []),
                error_message=s.error_message,
                updated_at=s.updated_at,
            )
        )

    return DataSourcesListResponse(
        total_sources=len(items),
        sources=items
    )
