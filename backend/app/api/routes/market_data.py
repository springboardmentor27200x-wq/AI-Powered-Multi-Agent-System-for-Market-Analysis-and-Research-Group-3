import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
import pandas as pd
from sqlalchemy.orm import Session
from backend.app.api.deps import get_current_user
from backend.app.core.config import settings
from backend.app.db.session import get_db
from backend.app.db import models
from backend.app.schemas.market_data import MarketDataResponse, OHLCVRecord, MarketDataSummary
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.data_service import data_service
from backend.app.services.provider_governance import classify_source_provenance

router = APIRouter()

PERIOD_DAYS_MAP: Dict[str, Optional[int]] = {
    "1mo": 31,
    "3mo": 92,
    "6mo": 184,
    "1y": 366,
    "2y": 732,
    "5y": 1827,
    "max": None,
}


def _evaluate_market_freshness(
    latest_trading_date: Optional[datetime.date],
    latest_retrieved_at: Optional[datetime.datetime],
    now_utc: datetime.datetime,
) -> Dict[str, Any]:
    """
    Computes genuine EOD market-data freshness taking weekends into account.
    Never labels stored EOD closes as real-time quotes.
    """
    if latest_trading_date is None:
        return {
            "is_stale": True,
            "freshness_status": "NO_DATA",
            "freshness_note": "No historical EOD OHLCV sessions stored for this security.",
        }

    now_ist = now_utc + datetime.timedelta(hours=5, minutes=30)
    today_ist = now_ist.date()
    # Roll back weekend days to identify expected latest weekday trading session
    expected_weekday = today_ist
    if expected_weekday.weekday() == 5:  # Saturday -> Friday
        expected_weekday -= datetime.timedelta(days=1)
    elif expected_weekday.weekday() == 6:  # Sunday -> Friday
        expected_weekday -= datetime.timedelta(days=2)

    calendar_lag_days = (today_ist - latest_trading_date).days
    weekday_lag = (expected_weekday - latest_trading_date).days

    retrieval_age_mins = None
    if latest_retrieved_at is not None:
        ret_utc = latest_retrieved_at if latest_retrieved_at.tzinfo else latest_retrieved_at.replace(tzinfo=datetime.timezone.utc)
        retrieval_age_mins = (now_utc - ret_utc).total_seconds() / 60.0

    # Weekend/holiday buffer: up to 1 extra weekday lag allowed cleanly for exchange holidays
    if weekday_lag <= 1:
        status_lbl = "CURRENT_EOD"
        is_stale = False
        if latest_trading_date == today_ist and now_ist.time() < datetime.time(15, 45):
            note = (
                f"Latest stored observation is {latest_trading_date.isoformat()} "
                "(delayed in-session observation before 15:30 IST close — not a finalized EOD close or real-time quote)."
            )
        else:
            note = f"Latest stored EOD close is {latest_trading_date.isoformat()} (within current trading/weekend window)."
    elif weekday_lag <= 3:
        status_lbl = "RECENT_TRADING_DAY"
        is_stale = bool(retrieval_age_mins is not None and retrieval_age_mins > settings.DATA_CACHE_EXPIRY_MINUTES)
        note = (
            f"Latest stored EOD close is {latest_trading_date.isoformat()} ({calendar_lag_days}d ago; "
            "may reflect an exchange holiday or awaiting daily refresh)."
        )
    else:
        status_lbl = "STALE"
        is_stale = True
        note = (
            f"Historical EOD archive ends on {latest_trading_date.isoformat()} ({calendar_lag_days} calendar days old). "
            "Not a live quote; click refresh to sync recent sessions."
        )

    return {
        "is_stale": is_stale,
        "freshness_status": status_lbl,
        "freshness_note": note,
    }


@router.get("/{stock_id}", response_model=MarketDataResponse, summary="Get Historical OHLCV Data")
def get_market_data(
    stock_id: int,
    period: str = Query("1y", description="Time period: 1mo, 3mo, 6mo, 1y, 2y, 5y, max"),
    start_date: Optional[datetime.date] = Query(None, description="Optional start date filter"),
    end_date: Optional[datetime.date] = Query(None, description="Optional end date filter"),
    auto_fetch: bool = Query(True, description="Automatically fetch data from provider if missing or stale"),
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    stock = db.query(models.Stock).filter(models.Stock.id == stock_id).first()
    if not stock:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stock with ID {stock_id} not found."
        )

    period_norm = (period or "1y").strip().lower()
    if period_norm not in PERIOD_DAYS_MAP:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Unsupported period '{period}'. Allowed values: 1mo, 3mo, 6mo, 1y, 2y, 5y, max.",
        )

    provider_warning = None
    if auto_fetch:
        try:
            ensure_res = data_service.ensure_stock_data_available(db, stock, period=period_norm)
            if ensure_res.get("freshness_warnings"):
                provider_warning = "; ".join(ensure_res["freshness_warnings"])
            elif isinstance(ensure_res.get("market_data"), dict) and ensure_res["market_data"].get("status") == "FAILED":
                provider_warning = ensure_res["market_data"].get("error") or "Upstream market data refresh failed; showing stored last-known-good records."
        except Exception as exc:
            provider_warning = f"Provider refresh warning ({type(exc).__name__}); showing stored last-known-good records."

    # Query ALL stored chronological prices first so rolling SMA 20/50/200 use true preceding history
    all_stored_prices = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == stock_id)
        .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
        .all()
    )

    total_stored_sessions = len(all_stored_prices)
    avail_start = all_stored_prices[0].date if all_stored_prices else None
    avail_end = all_stored_prices[-1].date if all_stored_prices else None

    # Precompute genuine rolling SMA 20 / 50 / 200 on full stored series (both raw close and adj_close)
    raw_s = pd.Series([float(p.close) for p in all_stored_prices], dtype=float)
    adj_s = pd.Series(
        [float(p.adj_close) if (p.adj_close is not None and float(p.adj_close) > 0) else float(p.close) for p in all_stored_prices],
        dtype=float,
    )
    sma20_raw = raw_s.rolling(window=20).mean()
    sma50_raw = raw_s.rolling(window=50).mean()
    sma200_raw = raw_s.rolling(window=200).mean()
    sma20_adj = adj_s.rolling(window=20).mean()
    sma50_adj = adj_s.rolling(window=50).mean()
    sma200_adj = adj_s.rolling(window=200).mean()

    sma_lookup: Dict[int, Dict[str, Optional[float]]] = {}
    for idx, p in enumerate(all_stored_prices):
        sma_lookup[p.id] = {
            "sma_20": round(float(sma20_raw.iloc[idx]), 2) if pd.notna(sma20_raw.iloc[idx]) else None,
            "sma_50": round(float(sma50_raw.iloc[idx]), 2) if pd.notna(sma50_raw.iloc[idx]) else None,
            "sma_200": round(float(sma200_raw.iloc[idx]), 2) if pd.notna(sma200_raw.iloc[idx]) else None,
            "sma_20_adj": round(float(sma20_adj.iloc[idx]), 2) if pd.notna(sma20_adj.iloc[idx]) else None,
            "sma_50_adj": round(float(sma50_adj.iloc[idx]), 2) if pd.notna(sma50_adj.iloc[idx]) else None,
            "sma_200_adj": round(float(sma200_adj.iloc[idx]), 2) if pd.notna(sma200_adj.iloc[idx]) else None,
        }

    # Resolve effective SQL period filter boundaries cleanly
    eff_end = end_date or avail_end
    lookback_days = PERIOD_DAYS_MAP[period_norm]
    if start_date is not None:
        eff_start = start_date
    elif lookback_days is not None and eff_end is not None:
        eff_start = eff_end - datetime.timedelta(days=lookback_days)
    else:
        eff_start = avail_start

    # Query filtered records directly from PostgreSQL according to effective dates
    query = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == stock_id)
    if eff_start is not None:
        query = query.filter(models.MarketPrice.date >= eff_start)
    if eff_end is not None:
        query = query.filter(models.MarketPrice.date <= eff_end)
    prices_records = query.order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc()).all()

    # Check coverage completeness cleanly
    incomplete_coverage = False
    if total_stored_sessions == 0:
        incomplete_coverage = True
        coverage_note = f"No OHLCV sessions stored in database for requested {period_norm.upper()} horizon."
    elif lookback_days is not None and avail_start is not None and eff_start is not None and avail_start > (eff_start + datetime.timedelta(days=15)):
        incomplete_coverage = True
        coverage_note = (
            f"Requested {period_norm.upper()} starting {eff_start.isoformat()}, but stored history starts "
            f"{avail_start.isoformat()} ({len(prices_records)} of {total_stored_sessions} stored sessions)."
        )
    else:
        coverage_note = (
            f"Showing {len(prices_records)} sessions ({prices_records[0].date.isoformat()} to {prices_records[-1].date.isoformat()}) "
            f"of {total_stored_sessions} stored sessions."
            if prices_records
            else f"Zero sessions match date range {eff_start} to {eff_end} ({total_stored_sessions} total stored)."
        )

    summary_dict = market_data_collector.compute_summary(db, stock_id)
    summary_dict["total_stored_sessions"] = total_stored_sessions
    summary = MarketDataSummary(**summary_dict)

    price_items = [
        OHLCVRecord(
            id=p.id,
            date=p.date,
            open=float(p.open),
            high=float(p.high),
            low=float(p.low),
            close=float(p.close),
            adj_close=float(p.adj_close) if p.adj_close is not None else None,
            volume=int(p.volume),
            source=p.source,
            retrieved_at=p.retrieved_at,
            **(sma_lookup.get(p.id) or {}),
        )
        for p in prices_records
    ]

    latest_retrieval = all_stored_prices[-1].retrieved_at if all_stored_prices else None
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    freshness = _evaluate_market_freshness(avail_end, latest_retrieval, now_utc)
    if provider_warning and freshness["freshness_status"] == "CURRENT_EOD":
        freshness["freshness_status"] = "RECENT_TRADING_DAY"

    src_prov = classify_source_provenance(
        [p.source for p in (prices_records or all_stored_prices) if getattr(p, "source", None)],
        provider_enabled=bool(settings.MARKET_DATA_PROVIDER_ENABLED),
    )
    src_disclosure: Optional[str] = None
    if src_prov["data_mode"] == "SYNTHETIC_DEMO":
        src_disclosure = (
            "Synthetic Demonstration Data: Stored OHLCV prices for this security use clearly labelled "
            "synthetic demonstration fixtures (synthetic_demo_fixture) with external provider feeds disabled; illustrative only."
        )
    elif src_prov["data_mode"] == "MIXED_SYNTHETIC_AND_PROVIDER":
        src_disclosure = (
            "Mixed Provenance Notice: Stored OHLCV history mixes synthetic demonstration fixtures and stored provider records; "
            "inspect the Source column per session."
        )

    return MarketDataResponse(
        stock_id=stock.id,
        ticker=stock.ticker,
        exchange=stock.exchange,
        provider_symbol=stock.provider_symbol,
        period=period_norm,
        requested_period=period_norm,
        effective_start_date=eff_start,
        effective_end_date=eff_end,
        available_start_date=avail_start,
        available_end_date=avail_end,
        total_stored_sessions=total_stored_sessions,
        incomplete_coverage=incomplete_coverage,
        coverage_note=coverage_note,
        freshness_status=freshness["freshness_status"],
        freshness_note=freshness["freshness_note"],
        provider_warning=provider_warning,
        source_mode=src_prov["data_mode"],
        is_synthetic_demo=src_prov["is_synthetic_demo"],
        source_disclosure=src_disclosure,
        summary=summary,
        prices=price_items,
        retrieved_at=latest_retrieval,
        is_stale=freshness["is_stale"],
    )
