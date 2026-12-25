from fastapi import APIRouter, Depends, HTTPException, Path, Response, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.refresh import RefreshRequest, RefreshResponse, JobStatusResponse
from backend.app.services.data_service import (
    RefreshConcurrencyError,
    RefreshCooldownError,
    RefreshInProgressError,
    RefreshRateLimitError,
    data_service,
)

router = APIRouter()


@router.post("/{stock_id}", response_model=RefreshResponse, summary="Manual Data Refresh")
def trigger_refresh(
    request: RefreshRequest,
    stock_id: int = Path(..., ge=1),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"message": f"Company with ID {stock_id} not found.", "error_code": "STOCK_NOT_FOUND"},
        )

    if getattr(stock, "instrument_type", "EQUITY") != "EQUITY":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "Manual company refresh applies only to listed equities, not benchmark market indices.",
                "error_code": "INDEX_REFRESH_NOT_SUPPORTED",
            },
        )

    try:
        job = data_service.trigger_manual_refresh(
            db=db,
            stock=stock,
            refresh_market_data=request.refresh_market_data,
            refresh_news=request.refresh_news,
            refresh_documents=request.refresh_documents,
            period=request.historical_period,
            user_id=current_user.id,
            enforce_controls=True,
        )
    except RefreshInProgressError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": f"A data refresh for {stock.ticker} is already in progress. Please wait a moment and try again.",
                "error_code": "REFRESH_IN_PROGRESS",
            },
            headers={"Retry-After": "15"},
        )
    except RefreshCooldownError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": f"Recent data refresh completed for {stock.ticker}. Please wait {exc.retry_after_seconds} seconds before refreshing again.",
                "error_code": "REFRESH_COOLDOWN_ACTIVE",
                "retry_after_seconds": exc.retry_after_seconds,
            },
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
    except RefreshRateLimitError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "Too many manual refresh requests in a short window. Please wait before refreshing again.",
                "error_code": "REFRESH_USER_RATE_LIMITED",
                "retry_after_seconds": exc.retry_after_seconds,
            },
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
    except RefreshConcurrencyError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "Data refresh workers are temporarily busy. Please retry shortly.",
                "error_code": "REFRESH_CONCURRENCY_LIMITED",
                "retry_after_seconds": exc.retry_after_seconds,
            },
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"message": str(exc), "error_code": "REFRESH_INVALID_TARGET"},
        )

    return RefreshResponse(
        job_id=job.id,
        stock_id=stock.id,
        ticker=stock.ticker,
        exchange=stock.exchange,
        status=job.status,
        records_ingested=job.records_ingested,
        records_skipped=job.records_skipped,
        details={"summary": job.error_details or "Completed successfully"},
        completed_at=job.completed_at
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse, summary="Get Ingestion Job Status")
def get_job_status(
    job_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    job = db.query(models.IngestionJob).filter(models.IngestionJob.id == job_id).first()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job with ID {job_id} not found."
        )
    return job
