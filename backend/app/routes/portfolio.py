from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import SavedStock, StockHistory, User
from app.dependencies import get_current_user, get_db
from app.routes.stock import validate_symbol
from app.schemas.portfolio import SavedStockCreate, SavedStockOut, StockHistoryOut

router = APIRouter()


@router.get("/watchlist", response_model=list[SavedStockOut])
def get_watchlist(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(SavedStock)
        .filter(SavedStock.user_id == current_user.id)
        .order_by(SavedStock.created_at.desc(), SavedStock.id.desc())
        .all()
    )


@router.post("/watchlist", response_model=SavedStockOut, status_code=201)
def add_to_watchlist(
    stock: SavedStockCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    symbol = validate_symbol(stock.symbol)
    existing = db.query(SavedStock).filter(
        SavedStock.user_id == current_user.id,
        SavedStock.symbol == symbol,
    ).first()
    if existing:
        return existing

    entry = SavedStock(
        user_id=current_user.id,
        symbol=symbol,
        company_name=stock.company_name,
        exchange="BSE" if symbol.endswith(".BO") else "NSE" if symbol.endswith(".NS") else None,
    )
    db.add(entry)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(SavedStock).filter(
            SavedStock.user_id == current_user.id,
            SavedStock.symbol == symbol,
        ).first()
        if existing:
            return existing
        raise
    db.refresh(entry)
    return entry


@router.delete("/watchlist/{symbol}", status_code=204)
def remove_from_watchlist(
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized = validate_symbol(symbol)
    entry = db.query(SavedStock).filter(
        SavedStock.user_id == current_user.id,
        SavedStock.symbol == normalized,
    ).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Stock is not in your watchlist")
    db.delete(entry)
    db.commit()


@router.get("/history", response_model=list[StockHistoryOut])
def get_stock_history(
    limit: int = Query(25, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(StockHistory)
        .filter(StockHistory.user_id == current_user.id)
        .order_by(StockHistory.last_viewed_at.desc(), StockHistory.id.desc())
        .limit(limit)
        .all()
    )


@router.delete("/history", status_code=204)
def clear_stock_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(StockHistory).filter(StockHistory.user_id == current_user.id).delete(synchronize_session=False)
    db.commit()
