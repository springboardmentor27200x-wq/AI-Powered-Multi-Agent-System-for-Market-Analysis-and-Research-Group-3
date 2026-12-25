import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user, require_admin
from backend.app.db import models
from backend.app.db.session import get_db
from backend.app.schemas.search_history import (
    SearchHistoryCreate,
    SearchHistoryResponse,
    SearchHistoryListResponse,
    SearchHistorySelectionUpdate
)
from backend.app.services.search_history_service import search_history_service

router = APIRouter()


@router.post("", response_model=SearchHistoryResponse, summary="Record Intentional Search Event")
def record_search(
    payload: SearchHistoryCreate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    entry = search_history_service.record_search(db, payload, user_id=current_user.id)
    return SearchHistoryResponse(
        id=entry.id,
        session_id=entry.session_id,
        search_query=entry.search_query,
        stock_id=entry.stock_id,
        exchange=entry.exchange,
        result_count=entry.result_count,
        status=entry.status,
        searched_at=entry.searched_at,
        selected_at=entry.selected_at
    )


@router.get("", response_model=SearchHistoryListResponse, summary="Admin: Retrieve Search History")
def get_search_history(
    session_id: Optional[str] = Query(None, description="Optional session filter"),
    user_id: Optional[int] = Query(None, description="Optional user ID filter"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    company: Optional[str] = Query(None, description="Filter by company name or ticker"),
    date_from: Optional[datetime.date] = Query(None, description="Start date filter"),
    date_to: Optional[datetime.date] = Query(None, description="End date filter"),
    admin_user: models.User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    items, total = search_history_service.get_history(
        db=db,
        session_id=session_id,
        user_id=user_id,
        limit=limit,
        offset=offset,
        company_filter=company,
        date_from=date_from,
        date_to=date_to
    )
    return SearchHistoryListResponse(
        session_id=session_id or "all",
        total_count=total,
        limit=limit,
        offset=offset,
        items=items
    )


@router.patch("/{history_id}/selection", response_model=SearchHistoryResponse, summary="Associate Selected Company with Search")
def update_search_selection(
    history_id: int,
    payload: SearchHistorySelectionUpdate,
    session_id: Optional[str] = Query(None, description="Optional session UUID"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    entry = search_history_service.record_selection(
        db=db,
        history_id=history_id,
        stock_id=payload.stock_id,
        session_id=session_id or payload.session_id or f"user-{current_user.id}",
        user_id=current_user.id,
        search_action_id=payload.search_action_id,
        allow_create_direct=False
    )
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Search history item {history_id} not found for your account."
        )
    return SearchHistoryResponse(
        id=entry.id,
        session_id=entry.session_id,
        search_query=entry.search_query,
        stock_id=entry.stock_id,
        stock_ticker=entry.stock.ticker if entry.stock else None,
        stock_name=entry.stock.name if entry.stock else None,
        exchange=entry.exchange,
        result_count=entry.result_count,
        status=entry.status,
        searched_at=entry.searched_at,
        selected_at=entry.selected_at
    )


@router.post("/selection", response_model=SearchHistoryResponse, summary="Record or Associate Selection with Search")
def record_general_selection(
    payload: SearchHistorySelectionUpdate,
    session_id: Optional[str] = Query(None, description="Optional session UUID"),
    history_id: Optional[int] = Query(None, description="Optional history ID"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    entry = search_history_service.record_selection(
        db=db,
        history_id=history_id,
        stock_id=payload.stock_id,
        session_id=session_id or payload.session_id or f"user-{current_user.id}",
        user_id=current_user.id,
        search_action_id=payload.search_action_id,
        allow_create_direct=False
    )
    if not entry:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Could not record selection for stock."
        )
    return SearchHistoryResponse(
        id=entry.id,
        session_id=entry.session_id,
        search_query=entry.search_query,
        stock_id=entry.stock_id,
        stock_ticker=entry.stock.ticker if entry.stock else None,
        stock_name=entry.stock.name if entry.stock else None,
        exchange=entry.exchange,
        result_count=entry.result_count,
        status=entry.status,
        searched_at=entry.searched_at,
        selected_at=entry.selected_at
    )


@router.delete("/{history_id}", summary="Delete Own Search History Item")
def delete_search_history_item(
    history_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    success = search_history_service.delete_history_item(
        db=db,
        history_id=history_id,
        user_id=current_user.id
    )
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"History item {history_id} not found or does not belong to your account."
        )
    return {"status": "DELETED", "id": history_id}
