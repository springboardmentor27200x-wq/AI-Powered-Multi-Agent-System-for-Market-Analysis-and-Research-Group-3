from typing import Optional, Dict
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.documents import DocumentListResponse, FinancialDocumentResponse
from backend.app.services.data_service import data_service
from backend.app.services.document_collector import evaluate_document_substantive_extraction

router = APIRouter()


@router.get("/{stock_id}", response_model=DocumentListResponse, summary="Get Available Financial Documents")
def get_documents(
    stock_id: int,
    category: Optional[str] = Query(None, description="Filter: Annual Report, Quarterly Result, Investor Presentation, Corporate Announcement"),
    auto_fetch: bool = Query(True, description="Fetch documents if missing"),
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

    query = db.query(models.FinancialDocument).filter(models.FinancialDocument.stock_id == stock_id)
    if category and category.strip().upper() != "ALL":
        query = query.filter(models.FinancialDocument.document_type.ilike(f"%{category.strip()}%"))

    docs = query.order_by(models.FinancialDocument.publication_date.desc().nullslast()).all()

    # Category counts
    all_docs = db.query(models.FinancialDocument).filter(models.FinancialDocument.stock_id == stock_id).all()
    cat_counts: Dict[str, int] = {}
    for d in all_docs:
        cat_counts[d.document_type] = cat_counts.get(d.document_type, 0) + 1

    source_statuses = {
        "Official Investor Relations": "AVAILABLE",
        "BSE/NSE Regulatory Portals": "RESTRICTED (Session gated)"
    }

    doc_responses = []
    for d in docs:
        is_sub, qual_note = evaluate_document_substantive_extraction(d)
        doc_responses.append(
            FinancialDocumentResponse(
                id=d.id,
                stock_id=d.stock_id,
                title=d.title,
                document_type=d.document_type,
                publication_date=d.publication_date,
                fiscal_year=d.fiscal_year,
                fiscal_quarter=d.fiscal_quarter,
                reporting_period=getattr(d, "reporting_period", None),
                source_url=d.source_url,
                source_name=d.source_name,
                file_format=d.file_format,
                file_size_bytes=d.file_size_bytes,
                page_count=d.page_count,
                extraction_status=d.extraction_status,
                extracted_summary=d.extracted_summary,
                is_substantive_extraction=is_sub,
                content_quality_note=qual_note,
                raw_metadata=d.raw_metadata,
                retrieved_at=d.retrieved_at
            )
        )

    latest_time = docs[0].retrieved_at if docs else None

    return DocumentListResponse(
        stock_id=stock.id,
        ticker=stock.ticker,
        exchange=stock.exchange,
        total_count=len(doc_responses),
        category_counts=cat_counts,
        documents=doc_responses,
        retrieved_at=latest_time,
        source_statuses=source_statuses
    )
