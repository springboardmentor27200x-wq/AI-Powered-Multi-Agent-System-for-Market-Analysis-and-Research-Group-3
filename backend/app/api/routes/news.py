from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.news import NewsListResponse, FinancialNewsResponse
from backend.app.services.data_service import data_service
from backend.app.services.news_collector import NewsCollector, classify_publisher

router = APIRouter()


@router.get("/{stock_id}", response_model=NewsListResponse, summary="Get Company Financial News")
def get_news(
    stock_id: int,
    source_type: Optional[str] = Query(None, description="Channel filter: RSS_FEED, FINANCIAL_PORTAL, EXCHANGE_ANNOUNCEMENT"),
    source_category: Optional[str] = Query(None, description="Publisher category filter: FINANCIAL_JOURNALISM, CORPORATE_ANNOUNCEMENT, REGULATORY_DISCLOSURE, MARKET_COMMENTARY"),
    limit: int = Query(50, ge=1, le=200),
    auto_fetch: bool = Query(True, description="Fetch news if missing or stale"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stock with ID {stock_id} not found."
        )

    if auto_fetch:
        data_service.ensure_stock_data_available(db, stock)

    query = db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == stock_id)
    if source_type and source_type.strip().upper() != "ALL":
        query = query.filter(models.FinancialNews.source_type == source_type.strip())

    raw_records = (
        query.order_by(models.FinancialNews.published_at.desc().nullslast(), models.FinancialNews.id.desc())
        .all()
    )

    cat_filter = source_category.strip().upper() if source_category and source_category.strip().upper() != "ALL" else None
    seen_urls = set()
    seen_titles = {}
    items = []

    for n in raw_records:
        if NewsCollector.is_duplicate_story(
            seen_urls,
            seen_titles,
            n.canonical_url,
            n.url,
            n.headline,
            n.published_at,
            n.retrieved_at,
        ):
            continue

        pub_cat = classify_publisher(n.publisher)
        if cat_filter and pub_cat != cat_filter:
            continue

        items.append(
            FinancialNewsResponse(
                id=n.id,
                stock_id=n.stock_id,
                headline=n.headline,
                publisher=n.publisher,
                url=n.url,
                canonical_url=n.canonical_url,
                content_hash=n.content_hash,
                published_at=n.published_at,
                retrieved_at=n.retrieved_at,
                source_type=n.source_type,
                source_name=n.source_name,
                source_category=pub_cat,
                excerpt=n.excerpt
            )
        )
        if len(items) >= limit:
            break

    latest_time = items[0].retrieved_at if items else (raw_records[0].retrieved_at if raw_records else None)

    return NewsListResponse(
        stock_id=stock.id,
        ticker=stock.ticker,
        exchange=stock.exchange,
        total_count=len(items),
        news=items,
        retrieved_at=latest_time,
        sources_used=["Google News RSS", "Yahoo Finance News"]
    )
