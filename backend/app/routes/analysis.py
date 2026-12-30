import logging
from datetime import date, timedelta

import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, Query

from app.analysis.agents import (
    fundamental_agent,
    fundamental_unavailable_agent,
    news_agent,
    risk_agent,
    technical_agent,
)
from app.analysis.schemas import StockAnalysis
from app.db.models import ActivityEvent, AgentSetting, User
from app.dependencies import get_current_user, get_db
from app.services.provider_cache import load_snapshot, save_snapshot
from app.routes.news import fetch_company_news
from app.routes.stock import (
    MIN_HISTORY_YEAR,
    fetch_best_price_points,
    fetch_price_points,
    resolve_date_range,
    validate_symbol,
)

router = APIRouter()
logger = logging.getLogger(__name__)
TECHNICAL_WARMUP_DAYS = 180


@router.get("/analysis", response_model=StockAnalysis)
def get_stock_analysis(
    symbol: str = Query(..., min_length=1),
    range_mode: str = Query("since_year", pattern="^(since_year|last_years|current_year|calendar_year|month|today|yesterday|last_week|last_month|last_3_months)$"),
    start_year: int = Query(2015, ge=MIN_HISTORY_YEAR),
    years: int = Query(5, ge=1, le=100),
    year: int = Query(date.today().year, ge=MIN_HISTORY_YEAR),
    month: int = Query(date.today().month, ge=1, le=12),
    force_exchange: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db=Depends(get_db),
):
    disabled = {}
    from app.db.database import SessionLocal
    settings_db = SessionLocal()
    try:
        disabled = {item.agent_name: item.enabled for item in settings_db.query(AgentSetting).all()}
    finally:
        settings_db.close()
    context = prepare_stock_analysis_context(
        symbol, range_mode, start_year, years, year, month, force_exchange, current_user,
    )
    analysis = run_individual_agents(context)
    for name in ("fundamental", "technical", "news", "risk"):
        if disabled.get(name) is False:
            analysis[name]["status"] = "unavailable"
            analysis[name]["limitations"].append(
                f"{name.title()} Agent is temporarily disabled by an administrator."
            )
        if hasattr(db, "add"):
            db.add(ActivityEvent(
                user_id=current_user.id,
                event_type="agent_execution",
                target=name,
                status="success" if analysis[name]["status"] in ("completed", "partial") else "failed",
                metadata_json={"symbol": context["symbol"]},
            ))
    if hasattr(db, "commit"):
        db.commit()
    return analysis


def prepare_stock_analysis_context(
    symbol: str,
    range_mode: str,
    start_year: int,
    years: int,
    year: int,
    month: int,
    force_exchange: bool,
    current_user: User,
) -> dict:
    """Fetch common provider inputs once so the dashboard and LangGraph share agent logic."""
    normalized = validate_symbol(symbol)
    start, end, _ = resolve_date_range(range_mode, start_year, years, year, month)
    data_symbol, points, provider_error, _ = fetch_best_price_points(
        normalized, start, end, force_requested_exchange=force_exchange
    )
    if not points:
        if provider_error:
            raise HTTPException(status_code=502, detail="Unable to fetch Yahoo Finance history for this ticker. Please try again later.") from provider_error
        raise HTTPException(status_code=404, detail=f"No usable daily price history found for {normalized}.")

    warmup_start = start - timedelta(days=TECHNICAL_WARMUP_DAYS)
    warmup_points, warmup_error, _ = fetch_price_points(data_symbol, warmup_start, end)
    if warmup_error:
        logger.warning("Technical indicator warm-up history unavailable for %s", data_symbol)
    technical_by_date = {point["date"]: point for point in warmup_points}
    technical_by_date.update({point["date"]: point for point in points})
    technical_points = [technical_by_date[day] for day in sorted(technical_by_date)]
    closes = pd.Series(
        [point["close"] for point in technical_points],
        index=pd.to_datetime([point["date"] for point in technical_points]),
        dtype=float,
    )

    fundamentals_key = data_symbol
    fundamental_fields = (
        "currentPrice", "regularMarketPrice", "trailingEps", "bookValue", "netIncomeToCommon",
        "totalStockholderEquity", "trailingPE", "priceToBook", "returnOnEquity",
    )
    try:
        info = yf.Ticker(data_symbol).info or {}
        clean_info = {}
        for field in fundamental_fields:
            try:
                clean_info[field] = float(info[field]) if info.get(field) is not None else None
            except (TypeError, ValueError):
                clean_info[field] = None
        info = clean_info
        save_snapshot("fundamentals", fundamentals_key, info)
        fundamental_error = None
        fundamental_stale_at = None
    except Exception as exc:
        logger.warning("Yahoo Finance fundamentals unavailable for %s (%s)", data_symbol, type(exc).__name__)
        snapshot = load_snapshot("fundamentals", fundamentals_key)
        if snapshot:
            info, _fetched_at = snapshot
            fundamental_stale_at = _fetched_at.isoformat()
            fundamental_error = None
        else:
            info = {}
            fundamental_stale_at = None
            fundamental_error = "Provider fundamentals could not be retrieved."

    try:
        news_result = fetch_company_news(data_symbol)
        news_error = None
    except HTTPException as exc:
        news_result = None
        news_error = exc.detail

    return {
        "symbol": normalized,
        "data_symbol": data_symbol,
        "start": start,
        "info": info,
        "fundamental_error": fundamental_error,
        "fundamental_stale_at": fundamental_stale_at,
        "news_result": news_result,
        "news_error": news_error,
        "technical_closes": closes,
        "closes": pd.Series(
            [point["close"] for point in points],
            index=pd.to_datetime([point["date"] for point in points]),
            dtype=float,
        ),
    }


def run_individual_agents(context: dict) -> dict:
    """Run deterministic Milestone 2 agents from shared price and provider inputs."""
    fundamental = (fundamental_unavailable_agent(context["fundamental_error"])
                   if context["fundamental_error"] else fundamental_agent(context["info"]))
    if context.get("fundamental_stale_at"):
        fundamental["limitations"].append(
            f"Showing stored fundamentals from {context['fundamental_stale_at']} because the live provider was unavailable."
        )
    return {
        "symbol": context["symbol"],
        "data_symbol": context["data_symbol"],
        "fundamental": fundamental,
        "technical": technical_agent(context["technical_closes"], visible_from=context["start"]),
        "news": news_agent(context["data_symbol"], context["news_result"],
                            unavailable_reason=context["news_error"]),
        "risk": risk_agent(context["closes"]),
    }
