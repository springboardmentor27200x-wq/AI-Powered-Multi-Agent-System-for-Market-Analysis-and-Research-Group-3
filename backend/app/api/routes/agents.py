from typing import Optional
import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.core.logging import logger
from backend.app.db.session import get_db
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.research_persistence_service import research_persistence_service
from backend.app.services.provider_governance import gemini_user_scope
from backend.app.schemas.agents import build_shared_agent_contract
from backend.app.db import models

router = APIRouter(prefix="/agents", tags=["Research Agents"])


def _ensure_equity_stock(db: Session, stock_id: int) -> None:
    st = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if st and getattr(st, "instrument_type", "EQUITY") != "EQUITY":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Company research agents apply only to listed equities, not benchmark indices.",
        )


@router.get("/fundamental/{stock_id}")
def get_fundamental_analysis(
    stock_id: int,
    force_refresh: bool = Query(False, description="Bypass saved cache and rerun analysis"),
    analysis_period: str = Query("1y", description="Analysis horizon scope (e.g. 1mo, 3mo, 6mo, 1y, 2y, 5y)"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Runs or retrieves the Fundamental Analysis Agent scoped to the authenticated user."""
    _ensure_equity_stock(db, stock_id)
    try:
        with gemini_user_scope(current_user):
            return fundamental_agent.analyze(
                db,
                stock_id,
                session_id=f"user-{current_user.id}",
                force_refresh=force_refresh,
                user_id=current_user.id,
                analysis_period=analysis_period,
            )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        corr_id = f"agt-{uuid.uuid4().hex[:8]}"
        logger.error(f"[{corr_id}] Fundamental agent error stock_id={stock_id}: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Fundamental analysis could not be completed at this time.", "error_code": "AGENT_EXECUTION_ERROR", "correlation_id": corr_id},
        )


@router.get("/technical/{stock_id}")
def get_technical_analysis(
    stock_id: int,
    force_refresh: bool = Query(False, description="Bypass saved cache and rerun analysis"),
    analysis_period: str = Query("1y", description="Historical OHLCV analysis period"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Runs or retrieves the Technical Analysis Agent scoped to the authenticated user."""
    _ensure_equity_stock(db, stock_id)
    try:
        with gemini_user_scope(current_user):
            return technical_agent.analyze(
                db,
                stock_id,
                session_id=f"user-{current_user.id}",
                force_refresh=force_refresh,
                user_id=current_user.id,
                analysis_period=analysis_period,
            )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        corr_id = f"agt-{uuid.uuid4().hex[:8]}"
        logger.error(f"[{corr_id}] Technical agent error stock_id={stock_id}: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Technical analysis could not be completed at this time.", "error_code": "AGENT_EXECUTION_ERROR", "correlation_id": corr_id},
        )


@router.get("/news-sentiment/{stock_id}")
def get_news_sentiment_analysis(
    stock_id: int,
    force_refresh: bool = Query(False, description="Bypass saved cache and rerun analysis"),
    analysis_period: str = Query("1y", description="Analysis period scope"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Runs or retrieves the News & Sentiment Analysis Agent scoped to the authenticated user."""
    _ensure_equity_stock(db, stock_id)
    try:
        with gemini_user_scope(current_user):
            return news_sentiment_agent.analyze(
                db,
                stock_id,
                session_id=f"user-{current_user.id}",
                force_refresh=force_refresh,
                user_id=current_user.id,
                analysis_period=analysis_period,
            )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        corr_id = f"agt-{uuid.uuid4().hex[:8]}"
        logger.error(f"[{corr_id}] News sentiment agent error stock_id={stock_id}: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "News sentiment analysis could not be completed at this time.", "error_code": "AGENT_EXECUTION_ERROR", "correlation_id": corr_id},
        )


@router.get("/risk/{stock_id}")
def get_risk_analysis(
    stock_id: int,
    force_refresh: bool = Query(False, description="Bypass saved cache and rerun analysis"),
    analysis_period: str = Query("1y", description="Historical OHLCV analysis period for risk calculation"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Runs or retrieves the Risk Analysis Agent scoped to the authenticated user."""
    _ensure_equity_stock(db, stock_id)
    try:
        with gemini_user_scope(current_user):
            return risk_agent.analyze(
                db,
                stock_id,
                session_id=f"user-{current_user.id}",
                force_refresh=force_refresh,
                user_id=current_user.id,
                analysis_period=analysis_period,
            )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        corr_id = f"agt-{uuid.uuid4().hex[:8]}"
        logger.error(f"[{corr_id}] Risk agent error stock_id={stock_id}: {type(e).__name__}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"message": "Risk analysis could not be completed at this time.", "error_code": "AGENT_EXECUTION_ERROR", "correlation_id": corr_id},
        )


@router.get("/history")
def list_research_history(
    stock_id: Optional[int] = Query(None, description="Filter by stock ID"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves paginated historical completed research executions owned strictly by current_user."""
    items, total = research_persistence_service.list_saved_research(
        db,
        user_id=current_user.id,
        stock_id=stock_id,
        limit=limit,
        offset=offset
    )
    return {
        "total_count": total,
        "limit": limit,
        "offset": offset,
        "items": items
    }


@router.get("/history/{result_id}")
def get_persisted_research_result(
    result_id: int,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieves a single saved research execution, strictly enforcing ownership."""
    row = (
        db.query(models.AgentResult, models.ResearchTask)
        .join(models.ResearchTask, models.AgentResult.research_task_id == models.ResearchTask.id)
        .filter(models.AgentResult.id == result_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Research result {result_id} not found.")

    agent_result, task = row
    is_admin = (current_user.role or "").upper() == "ADMIN"
    if task.user_id != current_user.id and not is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to another user's research record.")

    snapshot = dict(agent_result.analysis_output or {})
    snapshot["is_persisted_result"] = True
    snapshot["is_historical_snapshot"] = True
    snapshot["result_id"] = agent_result.id
    snapshot["agent_name"] = agent_result.agent_name
    snapshot["persisted_at"] = agent_result.created_at.isoformat() if agent_result.created_at else None
    snapshot["input_version"] = agent_result.input_version
    snapshot["methodology_version"] = agent_result.methodology_version
    snapshot["analysis_period"] = agent_result.analysis_period or snapshot.get("analysis_period") or "1y"
    if not snapshot.get("agent_contract"):
        snapshot["agent_contract"] = build_shared_agent_contract(
            agent_result.agent_name,
            snapshot,
            analysis_period=snapshot["analysis_period"],
            input_snapshot_id=agent_result.input_version,
            methodology_version=agent_result.methodology_version,
            preserve_missing_legacy_meta=True,
        )
    return snapshot
