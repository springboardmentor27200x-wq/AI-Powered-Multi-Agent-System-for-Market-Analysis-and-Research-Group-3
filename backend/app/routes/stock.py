import logging
import math
import re
import calendar
from datetime import date, datetime, timedelta, timezone
from math import ceil
from threading import Lock
from time import monotonic

import pandas as pd
import yfinance as yf
from fastapi import APIRouter, Depends, HTTPException, Query

from app.db.models import ActivityEvent, StockHistory, User
from app.services.provider_cache import load_snapshot, save_snapshot
from app.dependencies import get_current_user, get_db
from sqlalchemy.orm import Session

router = APIRouter()
CACHE_TTL_SECONDS = 300
_cache_lock = Lock()
_research_cache = {}
logger = logging.getLogger(__name__)
MIN_HISTORY_YEAR = 2010
OHLCV_FIELDS = ("Open", "High", "Low", "Close", "Volume")


def resolve_date_range(
    range_mode: str,
    start_year: int,
    years: int,
    year: int,
    month: int,
):
    today = date.today()

    if range_mode == "since_year":
        return date(start_year, 1, 1), None, f"Since {start_year}"
    if range_mode == "last_years":
        try:
            start = today.replace(year=today.year - years)
        except ValueError:
            start = today.replace(year=today.year - years, day=28)
        return start, None, f"Last {years} years"
    if range_mode == "today":
        return today, None, "Today"
    if range_mode == "yesterday":
        yesterday = today - timedelta(days=1)
        return yesterday, today, "Yesterday"
    if range_mode == "last_week":
        return today - timedelta(days=6), None, "Last 7 days"
    if range_mode in ("last_month", "last_3_months"):
        months = 1 if range_mode == "last_month" else 3
        month_index = today.year * 12 + today.month - 1 - months
        year_value, month_zero_based = divmod(month_index, 12)
        month_value = month_zero_based + 1
        start = date(year_value, month_value, min(today.day, calendar.monthrange(year_value, month_value)[1]))
        label = "Last month" if months == 1 else "Last 3 months"
        return start, None, label
    if range_mode == "current_year":
        return date(today.year, 1, 1), None, f"Current year ({today.year})"
    if range_mode == "calendar_year":
        if year > today.year:
            raise HTTPException(status_code=422, detail="Choose a year that has started")
        end = date(year + 1, 1, 1) if year < today.year else None
        return date(year, 1, 1), end, f"Calendar year {year}"
    if range_mode == "month":
        if year > today.year or (year == today.year and month > today.month):
            raise HTTPException(status_code=422, detail="Choose a month that has started")
        start = date(year, month, 1)
        if year == today.year and month == today.month:
            end = None
        elif month == 12:
            end = date(year + 1, 1, 1)
        else:
            end = date(year, month + 1, 1)
        return start, end, start.strftime("%B %Y")

    raise HTTPException(status_code=422, detail="Unsupported chart range")


def validate_symbol(symbol: str) -> str:
    normalized = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^_&-]{1,15}", normalized):
        raise HTTPException(status_code=422, detail="Enter a valid stock ticker symbol")
    return normalized


def validate_price_frame(prices: pd.DataFrame):
    """Validate provider observations and return usable close points plus a summary."""
    field_names = set(OHLCV_FIELDS)
    normalized_columns = {}
    for column in prices.columns:
        candidates = column if isinstance(column, tuple) else (column,)
        field = next((str(part) for part in candidates if str(part) in field_names), None)
        if field and field not in normalized_columns:
            normalized_columns[field] = column

    missing_fields = [field for field in OHLCV_FIELDS if field not in normalized_columns]
    quality = {
        "status": "passed",
        "source_rows": len(prices),
        "valid_rows": 0,
        "rejected_rows": 0,
        "duplicate_dates": 0,
        "missing_fields": missing_fields,
        "checks": ["valid dates", "unique dates", "finite numeric available OHLCV values", "OHLC price consistency", "nonnegative volume"],
    }
    if "Close" not in normalized_columns:
        quality["status"] = "unusable"
        quality["rejected_rows"] = len(prices)
        return [], quality

    parsed_dates = pd.to_datetime(prices.index, errors="coerce")
    dates = []
    for timestamp in parsed_dates:
        if pd.isna(timestamp):
            dates.append(None)
        else:
            dates.append(timestamp.date())

    date_counts = {}
    for day in dates:
        if day is not None:
            date_counts[day] = date_counts.get(day, 0) + 1
    duplicated_days = {day for day, count in date_counts.items() if count > 1}
    quality["duplicate_dates"] = len(duplicated_days)

    points = []
    for position, (timestamp, day) in enumerate(zip(prices.index, dates)):
        if day is None or day in duplicated_days:
            quality["rejected_rows"] += 1
            continue

        values = {}
        valid = True
        for field, column in normalized_columns.items():
            value = pd.to_numeric(pd.Series([prices.iloc[position][column]]), errors="coerce").iloc[0]
            if pd.isna(value) or not math.isfinite(float(value)):
                valid = False
                break
            values[field] = float(value)

        if valid:
            close = values["Close"]
            valid = close > 0
            for field in ("Open", "High", "Low"):
                if field in values and values[field] <= 0:
                    valid = False
            if "Volume" in values and values["Volume"] < 0:
                valid = False
            if all(field in values for field in ("Open", "High", "Low", "Close")):
                valid = valid and values["High"] >= values["Low"]
                valid = valid and values["Low"] <= values["Open"] <= values["High"]
                valid = valid and values["Low"] <= close <= values["High"]

        if not valid:
            quality["rejected_rows"] += 1
            continue

        point = {"date": day.isoformat(), "close": values["Close"]}
        for field in ("Open", "High", "Low"):
            if field in values:
                point[field.lower()] = values[field]
        if "Volume" in values:
            point["volume"] = int(values["Volume"])
        points.append(point)

    points.sort(key=lambda point: point["date"])
    quality["valid_rows"] = len(points)
    if missing_fields:
        quality["status"] = "partial"
    elif quality["rejected_rows"]:
        quality["status"] = "passed_with_exclusions"
    return points, quality


def fetch_price_points(symbol: str, start_date: date, end_date: date | None):
    cache_key = f"{symbol}:{start_date.isoformat()}:{end_date.isoformat() if end_date else 'latest'}"
    def stale_result(error=None):
        snapshot = load_snapshot("stock_prices", cache_key)
        if snapshot:
            points, fetched_at = snapshot
            return points, None, {
                "status": "stale_fallback", "source_rows": len(points), "valid_rows": len(points),
                "rejected_rows": 0, "duplicate_dates": 0, "missing_fields": [], "checks": [],
                "stale": True, "retrieved_at": fetched_at.isoformat(),
                "stale_reason": "Live price data was unavailable; showing the last successful snapshot.",
            }
        return [], error, {"status": "unavailable", "source_rows": 0, "valid_rows": 0, "rejected_rows": 0, "duplicate_dates": 0, "missing_fields": list(OHLCV_FIELDS), "checks": []}
    try:
        prices = yf.Ticker(symbol).history(
            start=start_date.isoformat(),
            end=end_date.isoformat() if end_date else None,
            interval="1d",
            auto_adjust=False,
            actions=False,
        )
    except Exception as exc:
        logger.warning("Yahoo Finance request failed for %s", symbol, exc_info=True)
        return stale_result(exc)

    if not isinstance(prices, pd.DataFrame) or prices.empty:
        return stale_result()

    points, quality = validate_price_frame(prices)
    if points:
        save_snapshot("stock_prices", cache_key, points)
    else:
        return stale_result()
    if quality["rejected_rows"] or quality["missing_fields"]:
        logger.warning(
            "Price data validation for %s: %s valid, %s rejected, %s duplicate dates, missing fields %s",
            symbol,
            quality["valid_rows"],
            quality["rejected_rows"],
            quality["duplicate_dates"],
            quality["missing_fields"],
        )
    return points, None, quality


def minimum_expected_observations(start_date: date, end_date: date | None) -> int:
    """Conservative minimum for a daily series; leaves room for holidays and listing gaps."""
    requested_end = min(end_date or date.today(), date.today())
    calendar_days = max((requested_end - start_date).days + 1, 1)
    return max(2, ceil(calendar_days * 0.45))


def fetch_best_price_points(
    symbol: str,
    start_date: date,
    end_date: date | None,
    force_requested_exchange: bool = False,
):
    """Prefer fuller NSE history unless the user explicitly selected an exchange."""
    data_symbol = symbol
    points, provider_error, quality = fetch_price_points(data_symbol, start_date, end_date)
    minimum_rows = minimum_expected_observations(start_date, end_date)

    if symbol.endswith(".BO") and len(points) < minimum_rows and not force_requested_exchange:
        nse_symbol = f"{symbol[:-3]}.NS"
        nse_points, nse_error, nse_quality = fetch_price_points(nse_symbol, start_date, end_date)
        if len(nse_points) > len(points):
            data_symbol, points, provider_error, quality = nse_symbol, nse_points, nse_error, nse_quality

    return data_symbol, points, provider_error, quality


def fetch_stock_research(
    symbol: str,
    start_date: date,
    end_date: date | None,
    range_label: str,
    force_exchange: bool = False,
):
    with _cache_lock:
        cache_key = (symbol, start_date, end_date, force_exchange)
        cached = _research_cache.get(cache_key)
        if cached and monotonic() - cached[0] < CACHE_TTL_SECONDS:
            return cached[1]

        data_symbol, points, provider_error, data_quality = fetch_best_price_points(
            symbol, start_date, end_date, force_requested_exchange=force_exchange
        )

        if not points:
            if provider_error:
                raise HTTPException(
                    status_code=502,
                    detail="Unable to fetch Yahoo Finance history for this ticker. Please try again later.",
                ) from provider_error
            fallback = f" or its NSE listing {data_symbol}" if data_symbol != symbol else ""
            raise HTTPException(
                status_code=404,
                detail=f"No usable daily price history found for {symbol}{fallback}.",
            )

        latest_close = points[-1]["close"]
        previous_close = points[-2]["close"] if len(points) >= 2 else None
        change = latest_close - previous_close if previous_close is not None else None
        change_percent = f"{(change / previous_close * 100):+.2f}%" if previous_close else None
        result = {
            "symbol": symbol,
            "data_symbol": data_symbol,
            "range_label": range_label,
            "currency": "INR" if data_symbol.endswith((".BO", ".NS")) else "USD",
            "price": latest_close,
            "change": change,
            "change_percent": change_percent,
            "points": points,
            "data_quality": data_quality,
            "source": "Yahoo Finance via yfinance",
        }
        _research_cache[cache_key] = (monotonic(), result)
        return result


@router.get("/research")
def get_stock_research(
    symbol: str = Query(..., min_length=1),
    range_mode: str = Query(
        "since_year",
        pattern="^(since_year|last_years|current_year|calendar_year|month|today|yesterday|last_week|last_month|last_3_months)$",
    ),
    start_year: int = Query(2015, ge=MIN_HISTORY_YEAR, le=date.today().year),
    years: int = Query(5, ge=1, le=max(date.today().year - MIN_HISTORY_YEAR, 1)),
    year: int = Query(date.today().year, ge=MIN_HISTORY_YEAR, le=date.today().year),
    month: int = Query(date.today().month, ge=1, le=12),
    force_exchange: bool = Query(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    normalized_symbol = validate_symbol(symbol)
    start_date, end_date, range_label = resolve_date_range(
        range_mode,
        start_year,
        years,
        year,
        month,
    )
    result = fetch_stock_research(
        normalized_symbol, start_date, end_date, range_label, force_exchange=force_exchange
    )
    try:
        history_entry = db.query(StockHistory).filter(
            StockHistory.user_id == current_user.id,
            StockHistory.symbol == normalized_symbol,
        ).first()
        if history_entry:
            history_entry.last_viewed_at = datetime.now(timezone.utc)
            history_entry.view_count += 1
        else:
            db.add(StockHistory(
                user_id=current_user.id,
                symbol=normalized_symbol,
                exchange="BSE" if normalized_symbol.endswith(".BO") else "NSE" if normalized_symbol.endswith(".NS") else None,
            ))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Unable to save recent stock history for user %s", current_user.id)
    db.add(ActivityEvent(
        user_id=current_user.id,
        event_type="stock_search",
        target=normalized_symbol,
        status="success",
    ))
    db.commit()
    return result
