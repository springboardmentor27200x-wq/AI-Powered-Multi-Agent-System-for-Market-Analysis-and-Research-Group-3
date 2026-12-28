"""Market Intelligence Overview, Indian Index KPIs, Movers, Most-Searched, and Personalized Recents."""

import datetime
import time
from threading import Lock
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.api.routes.market_data import _evaluate_market_freshness
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.services.data_service import data_service
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.provider_governance import classify_source_provenance, is_synthetic_source

IST_ZONE = ZoneInfo("Asia/Kolkata")

PROVIDER_USAGE_DISCLOSURE = (
    "Market indices and EOD equities are sourced from public yfinance feeds strictly for research prototype demonstration "
    "(non-commercial, unredistributable, end-of-day / delayed; never real-time exchange feeds)."
)
SYNTHETIC_DEMO_USAGE_DISCLOSURE = (
    "Synthetic Demonstration Mode: Stored market indices and EOD equities are clearly labelled synthetic demonstration fixtures "
    "(synthetic_demo_fixture) with external yfinance feeds disabled; illustrative demonstration values only, never real-time exchange quotes."
)
MIXED_PROVENANCE_USAGE_DISCLOSURE = (
    "Mixed Provenance Notice: Stored market observations include both synthetic demonstration fixtures (synthetic_demo_fixture) "
    "and public yfinance EOD records (inspect individual source attributions); never real-time exchange quotes."
)
DISABLED_NO_DATA_DISCLOSURE = (
    "External market data feeds (yfinance) are disabled by configuration and no market index observations are currently stored."
)

SUPPORTED_INDICES: List[Dict[str, str]] = [
    {
        "symbol": "NIFTY50",
        "display_name": "NIFTY 50",
        "exchange": "NSE_INDEX",
        "provider_symbol": "^NSEI",
        "instrument_role": "BENCHMARK_INDEX",
        "sector": "Market Benchmark",
        "industry": "Broad Large-Cap Equity Index (NSE)",
    },
    {
        "symbol": "SENSEX",
        "display_name": "SENSEX",
        "exchange": "BSE_INDEX",
        "provider_symbol": "^BSESN",
        "instrument_role": "BENCHMARK_INDEX",
        "sector": "Market Benchmark",
        "industry": "BSE 30 Sensitive Equity Index",
    },
    {
        "symbol": "NIFTYBANK",
        "display_name": "NIFTY BANK",
        "exchange": "NSE_INDEX",
        "provider_symbol": "^NSEBANK",
        "instrument_role": "SECTOR_INDEX",
        "sector": "Banking & Financials",
        "industry": "NSE Liquid Banking Sector Index",
    },
    {
        "symbol": "INDIAVIX",
        "display_name": "INDIA VIX",
        "exchange": "NSE_INDEX",
        "provider_symbol": "^INDIAVIX",
        "instrument_role": "VOLATILITY_INDEX",
        "sector": "Volatility",
        "industry": "Implied 30-Day Annualized Volatility Index",
    },
]

INDEX_BY_SYMBOL: Dict[str, Dict[str, str]] = {x["symbol"]: x for x in SUPPORTED_INDICES}

INDEX_TREND_PERIOD_DAYS: Dict[str, int] = {
    "1w": 8,
    "1mo": 31,
    "3mo": 92,
    "6mo": 184,
    "1y": 366,
}

# Static educational NIFTY 50 reference symbols only (snapshot list, NOT an authoritative live NSE Constituent feed).
# Without a live constituent feed, movers strictly retain 'Tracked Companies' / PARTIAL_TRACKED_UNIVERSE.
NIFTY50_CONSTITUENT_TICKERS = frozenset({
    "ADANIENT", "ADANIPORTS", "APOLLOHOSP", "ASIANPAINT", "AXISBANK",
    "BAJAJ-AUTO", "BAJFINANCE", "BAJAJFINSV", "BEL", "BHARTIARTL",
    "BPCL", "BRITANNIA", "CIPLA", "COALINDIA", "DRREDDY",
    "EICHERMOT", "ETERNAL", "GRASIM", "HCLTECH", "HDFCBANK",
    "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDUNILVR", "ICICIBANK",
    "INDUSINDBK", "INFY", "ITC", "JIOFIN", "JSWSTEEL",
    "KOTAKBANK", "LT", "M&M", "MARUTI", "NESTLEIND",
    "NTPC", "ONGC", "POWERGRID", "RELIANCE", "SBILIFE",
    "SBIN", "SHRIRAMFIN", "SUNPHARMA", "TATACONSUM", "TATAMOTORS",
    "TATASTEEL", "TCS", "TECHM", "TITAN", "TRENT", "ULTRACEMCO", "WIPRO",
})

# In-process bounded cooldown / coalescing state so repeated Overview page loads never spam external providers
_INDEX_FETCH_COOLDOWN_GUARD = Lock()
_INDEX_LAST_ATTEMPT_TS: Dict[str, float] = {}
_INDEX_LAST_ERROR: Dict[str, Optional[str]] = {}
_FAILURE_COOLDOWN_SECONDS = 300.0


def reset_market_intelligence_runtime_cache() -> None:
    """Clears in-process cooldown tracking cleanly (used by isolated tests)."""
    with _INDEX_FETCH_COOLDOWN_GUARD:
        _INDEX_LAST_ATTEMPT_TS.clear()
        _INDEX_LAST_ERROR.clear()


def get_indian_market_status(now_utc: Optional[datetime.datetime] = None) -> Dict[str, Any]:
    """
    Reports Indian market session status in Asia/Kolkata (IST) without guessing unverified exchange holidays.
    """
    ref_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    if ref_utc.tzinfo is None:
        ref_utc = ref_utc.replace(tzinfo=datetime.timezone.utc)
    now_ist = ref_utc.astimezone(IST_ZONE)
    weekday = now_ist.weekday()  # 0=Mon..6=Sun

    if weekday >= 5:
        return {
            "status": "CLOSED_WEEKEND",
            "label": "Market Closed (Weekend)",
            "timezone": "Asia/Kolkata",
            "ist_timestamp": now_ist.isoformat(),
            "standard_session_hours": "09:15–15:30 IST (Mon–Fri)",
            "is_holiday_calendar_verified": False,
            "note": "NSE and BSE equity markets are closed on Saturdays and Sundays (IST).",
        }

    return {
        "status": "UNAVAILABLE",
        "label": "Market Status Unavailable",
        "timezone": "Asia/Kolkata",
        "ist_timestamp": now_ist.isoformat(),
        "standard_session_hours": "09:15–15:30 IST (Mon–Fri)",
        "is_holiday_calendar_verified": False,
        "note": (
            "Market Status Unavailable — standard NSE/BSE equity session hours are 09:15–15:30 IST Mon–Fri, "
            "but an authoritative exchange holiday & special-session feed is not connected."
        ),
    }


def ensure_index_instruments(db: Session) -> Dict[str, models.Stock]:
    """Idempotently creates or retrieves the 4 supported market index rows with instrument_type='INDEX'."""
    out: Dict[str, models.Stock] = {}
    for spec in SUPPORTED_INDICES:
        row = (
            db.query(models.Stock)
            .filter(
                models.Stock.ticker == spec["symbol"],
                models.Stock.exchange == spec["exchange"],
            )
            .first()
        )
        if not row:
            row = models.Stock(
                ticker=spec["symbol"],
                name=spec["display_name"],
                exchange=spec["exchange"],
                instrument_type="INDEX",
                sector=spec["sector"],
                industry=spec["industry"],
                currency="INR",
                provider_symbol=spec["provider_symbol"],
            )
            try:
                db.add(row)
                db.commit()
                db.refresh(row)
            except IntegrityError:
                db.rollback()
                row = (
                    db.query(models.Stock)
                    .filter(
                        models.Stock.ticker == spec["symbol"],
                        models.Stock.exchange == spec["exchange"],
                    )
                    .first()
                )
        elif getattr(row, "instrument_type", "EQUITY") != "INDEX":
            row.instrument_type = "INDEX"
            db.commit()
            db.refresh(row)
        if row:
            out[spec["symbol"]] = row
    return out


def _should_refresh_index(db: Session, stock: models.Stock, force_refresh: bool) -> bool:
    if not settings.MARKET_DATA_PROVIDER_ENABLED:
        return False
    if settings.TESTING and not force_refresh:
        return False

    now_mono = time.monotonic()
    with _INDEX_FETCH_COOLDOWN_GUARD:
        last_att = _INDEX_LAST_ATTEMPT_TS.get(stock.ticker)
        last_err = _INDEX_LAST_ERROR.get(stock.ticker)
        if not force_refresh and last_att is not None:
            cooldown = _FAILURE_COOLDOWN_SECONDS if last_err else float(settings.DATA_CACHE_EXPIRY_MINUTES * 60)
            if (now_mono - last_att) < cooldown:
                return False

    if force_refresh:
        return True

    latest = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == stock.id)
        .order_by(desc(models.MarketPrice.retrieved_at))
        .first()
    )
    if not latest:
        return True
    now_utc = datetime.datetime.now(datetime.timezone.utc)
    ret_utc = latest.retrieved_at if latest.retrieved_at.tzinfo else latest.retrieved_at.replace(tzinfo=datetime.timezone.utc)
    return (now_utc - ret_utc).total_seconds() > (settings.DATA_CACHE_EXPIRY_MINUTES * 60)


def sync_index_if_needed(
    db: Session,
    stock: models.Stock,
    period: str = "1y",
    force_refresh: bool = False,
) -> Optional[str]:
    """Bounded per-instrument locked index refresh returning optional provider warning."""
    if not settings.MARKET_DATA_PROVIDER_ENABLED:
        return "Market data provider requests are disabled by configuration; displaying stored records only."

    if not _should_refresh_index(db, stock, force_refresh=force_refresh):
        with _INDEX_FETCH_COOLDOWN_GUARD:
            return _INDEX_LAST_ERROR.get(stock.ticker)

    with data_service._get_stock_lock(stock.id):
        # Double-check inside lock to coalesce concurrent Overview callers cleanly
        if not _should_refresh_index(db, stock, force_refresh=force_refresh):
            with _INDEX_FETCH_COOLDOWN_GUARD:
                return _INDEX_LAST_ERROR.get(stock.ticker)

        warning: Optional[str] = None
        try:
            res = market_data_collector.collect_and_store(db, stock, period=period)
            if res.get("status") != "SUCCESS":
                warning = str(res.get("error") or "Upstream index data unavailable; displaying stored fallback.")
        except Exception as exc:
            warning = f"Upstream index fetch failed ({type(exc).__name__}); serving stored last-known-good records."
            logger.warning(f"Index refresh error for {stock.ticker}: {warning}")

        with _INDEX_FETCH_COOLDOWN_GUARD:
            _INDEX_LAST_ATTEMPT_TS[stock.ticker] = time.monotonic()
            _INDEX_LAST_ERROR[stock.ticker] = warning
        return warning


def get_indices_snapshot(
    db: Session,
    refresh: bool = False,
    now_utc: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """Returns KPI card payloads for NIFTY 50, SENSEX, NIFTY BANK, and INDIA VIX."""
    ref_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    idx_rows = ensure_index_instruments(db)
    cards: List[Dict[str, Any]] = []
    provider_warnings: List[str] = []
    observed_sources: List[str] = []

    for spec in SUPPORTED_INDICES:
        sym = spec["symbol"]
        st = idx_rows.get(sym)
        if not st:
            continue

        warn = sync_index_if_needed(db, st, period="1y", force_refresh=refresh)
        if warn and warn not in provider_warnings:
            provider_warnings.append(f"{spec['display_name']}: {warn}")

        recent_bars = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == st.id)
            .order_by(desc(models.MarketPrice.date), desc(models.MarketPrice.id))
            .limit(2)
            .all()
        )
        total_cnt = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == st.id)
            .count()
        )

        if not recent_bars:
            cards.append({
                "stock_id": st.id,
                "symbol": sym,
                "display_name": spec["display_name"],
                "exchange": spec["exchange"],
                "provider_symbol": spec["provider_symbol"],
                "instrument_role": spec["instrument_role"],
                "latest_value": None,
                "previous_close": None,
                "absolute_change": None,
                "pct_change": None,
                "observation_date": None,
                "retrieved_at": None,
                "source_attribution": st.provider_symbol,
                "freshness_status": "NO_DATA",
                "data_tier": "UNAVAILABLE",
                "is_stale": True,
                "data_points_count": 0,
                "freshness_note": "No validated index observations stored.",
                "interpretation_hint": (
                    "Volatility expectation index (rising value = higher expected volatility)."
                    if spec["instrument_role"] == "VOLATILITY_INDEX"
                    else None
                ),
            })
            continue

        latest = recent_bars[0]
        if latest.source:
            observed_sources.append(str(latest.source))
        prev = recent_bars[1] if len(recent_bars) > 1 else None
        latest_val = round(float(latest.close), 2)
        prev_val = round(float(prev.close), 2) if prev else None
        abs_chg = round(latest_val - prev_val, 2) if prev_val is not None else None
        pct_chg = round((abs_chg / prev_val) * 100.0, 2) if (abs_chg is not None and prev_val and prev_val > 0) else None

        fresh = _evaluate_market_freshness(latest.date, latest.retrieved_at, ref_utc)
        if fresh["freshness_status"] == "STALE":
            data_tier = "STALE"
        else:
            # yfinance daily/session bars are never verified low-latency real-time exchange quotes
            data_tier = "END_OF_DAY"

        interp_hint = None
        if spec["instrument_role"] == "VOLATILITY_INDEX" and abs_chg is not None:
            if abs_chg > 0:
                interp_hint = f"Implied volatility expectations rose (+{abs_chg:.2f} pts); indicates higher expected short-term dispersion, not equity price return."
            elif abs_chg < 0:
                interp_hint = f"Implied volatility expectations eased ({abs_chg:.2f} pts); indicates lower expected short-term dispersion."
            else:
                interp_hint = "Implied volatility expectations unchanged vs prior session."

        cards.append({
            "stock_id": st.id,
            "symbol": sym,
            "display_name": spec["display_name"],
            "exchange": spec["exchange"],
            "provider_symbol": spec["provider_symbol"],
            "instrument_role": spec["instrument_role"],
            "latest_value": latest_val,
            "previous_close": prev_val,
            "absolute_change": abs_chg,
            "pct_change": pct_chg,
            "observation_date": latest.date.isoformat() if latest.date else None,
            "retrieved_at": latest.retrieved_at.isoformat() if latest.retrieved_at else None,
            "source_attribution": f"{latest.source or 'Source unavailable'} ({spec['provider_symbol']})",
            "freshness_status": fresh["freshness_status"],
            "data_tier": data_tier,
            "is_stale": fresh["is_stale"],
            "data_points_count": total_cnt,
            "freshness_note": fresh["freshness_note"],
            "interpretation_hint": interp_hint,
        })

    prov = classify_source_provenance(
        observed_sources,
        provider_enabled=bool(settings.MARKET_DATA_PROVIDER_ENABLED),
    )
    if prov["data_mode"] == "SYNTHETIC_DEMO":
        usage_disclosure = SYNTHETIC_DEMO_USAGE_DISCLOSURE
    elif prov["data_mode"] == "MIXED_SYNTHETIC_AND_PROVIDER":
        usage_disclosure = MIXED_PROVENANCE_USAGE_DISCLOSURE
    elif prov["data_mode"] == "NO_DATA_PROVIDER_DISABLED":
        usage_disclosure = DISABLED_NO_DATA_DISCLOSURE
    else:
        usage_disclosure = PROVIDER_USAGE_DISCLOSURE

    return {
        "indices": cards,
        "provider_enabled": bool(settings.MARKET_DATA_PROVIDER_ENABLED),
        "provider_warnings": provider_warnings,
        "data_mode": prov["data_mode"],
        "is_synthetic_demo": prov["is_synthetic_demo"],
        "usage_disclosure": usage_disclosure,
    }


def get_index_trend(
    db: Session,
    index_symbol: str,
    period: str = "3mo",
    refresh: bool = False,
    now_utc: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """Returns validated historical OHLC/Close observations for a supported market index without interpolation."""
    sym_clean = (index_symbol or "NIFTY50").strip().upper()
    if sym_clean not in INDEX_BY_SYMBOL:
        raise ValueError(f"Unsupported market index '{index_symbol}'. Supported: {', '.join(INDEX_BY_SYMBOL.keys())}")

    period_norm = (period or "3mo").strip().lower()
    if period_norm not in INDEX_TREND_PERIOD_DAYS:
        raise ValueError(f"Unsupported trend period '{period}'. Allowed: {', '.join(INDEX_TREND_PERIOD_DAYS.keys())}")

    idx_rows = ensure_index_instruments(db)
    st = idx_rows[sym_clean]
    warn = sync_index_if_needed(db, st, period="1y", force_refresh=refresh)

    all_rows = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == st.id)
        .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
        .all()
    )
    total_stored = len(all_rows)
    if total_stored == 0:
        return {
            "symbol": sym_clean,
            "display_name": INDEX_BY_SYMBOL[sym_clean]["display_name"],
            "provider_symbol": st.provider_symbol,
            "instrument_role": INDEX_BY_SYMBOL[sym_clean]["instrument_role"],
            "period": period_norm,
            "observations": [],
            "observations_count": 0,
            "total_stored_sessions": 0,
            "available_start_date": None,
            "available_end_date": None,
            "incomplete_coverage": True,
            "coverage_note": "No validated historical observations stored for this index.",
            "source_attribution": (
                f"yfinance ({st.provider_symbol})"
                if settings.MARKET_DATA_PROVIDER_ENABLED
                else f"No stored observations ({st.provider_symbol}; provider disabled)"
            ),
            "is_synthetic_demo": False,
            "last_updated_at": None,
            "provider_warning": warn,
        }

    avail_start = all_rows[0].date
    avail_end = all_rows[-1].date
    lookback = INDEX_TREND_PERIOD_DAYS[period_norm]
    cutoff = avail_end - datetime.timedelta(days=lookback)
    sliced = [r for r in all_rows if r.date >= cutoff]

    incomplete = avail_start > (cutoff + datetime.timedelta(days=5))
    cov_note = (
        f"Showing {len(sliced)} validated trading sessions ({sliced[0].date.isoformat()} to {sliced[-1].date.isoformat()}) "
        f"of {total_stored} stored sessions; missing weekend/holiday sessions are not interpolated."
        if sliced
        else f"No observations within {period_norm.upper()} cutoff."
    )
    if incomplete:
        cov_note += f" Available archive begins {avail_start.isoformat()}."

    latest_ret = all_rows[-1].retrieved_at.isoformat() if all_rows[-1].retrieved_at else None
    src_set = sorted({str(r.source or "Source unavailable") for r in sliced}) or ["Source unavailable"]

    return {
        "symbol": sym_clean,
        "display_name": INDEX_BY_SYMBOL[sym_clean]["display_name"],
        "provider_symbol": st.provider_symbol,
        "instrument_role": INDEX_BY_SYMBOL[sym_clean]["instrument_role"],
        "period": period_norm,
        "observations": [
            {
                "date": r.date.isoformat(),
                "open": round(float(r.open), 2),
                "high": round(float(r.high), 2),
                "low": round(float(r.low), 2),
                "close": round(float(r.close), 2),
                "volume": int(r.volume or 0),
            }
            for r in sliced
        ],
        "observations_count": len(sliced),
        "total_stored_sessions": total_stored,
        "available_start_date": avail_start.isoformat(),
        "available_end_date": avail_end.isoformat(),
        "incomplete_coverage": incomplete,
        "coverage_note": cov_note,
        "source_attribution": f"{', '.join(src_set)} ({st.provider_symbol})",
        "is_synthetic_demo": any(is_synthetic_source(s) for s in src_set),
        "last_updated_at": latest_ret,
        "provider_warning": warn,
    }


def get_market_movers(db: Session, limit: int = 5) -> Dict[str, Any]:
    """
    Computes Top Gainers, Losers, and Most Active strictly across stored EQUITY stocks
    with compatible session dates and explicit universe/coverage disclosures.
    Never makes bulk external network calls on load.
    """
    equities = (
        db.query(models.Stock)
        .filter(models.Stock.instrument_type == "EQUITY")
        .order_by(models.Stock.id.asc())
        .all()
    )

    candidates: List[Dict[str, Any]] = []
    for st in equities:
        bars = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == st.id)
            .order_by(desc(models.MarketPrice.date), desc(models.MarketPrice.id))
            .limit(2)
            .all()
        )
        if len(bars) < 2:
            continue
        latest, prev = bars[0], bars[1]
        latest_c = float(latest.close) if latest.close is not None else 0.0
        prev_c = float(prev.close) if prev.close is not None else 0.0
        if latest_c <= 0 or prev_c <= 0 or latest.date <= prev.date:
            continue
        ret_pct = round(((latest_c - prev_c) / prev_c) * 100.0, 2)
        candidates.append({
            "stock_id": st.id,
            "ticker": st.ticker,
            "company_name": st.name,
            "exchange": st.exchange,
            "latest_price": round(latest_c, 2),
            "previous_close": round(prev_c, 2),
            "daily_change": round(latest_c - prev_c, 2),
            "daily_return_pct": ret_pct,
            "volume": int(latest.volume) if latest.volume is not None else 0,
            "observation_date": latest.date.isoformat(),
            "previous_session_date": prev.date.isoformat(),
            "observation_date_obj": latest.date,
            "prev_date_obj": prev.date,
            "retrieved_at": latest.retrieved_at.isoformat() if latest.retrieved_at else None,
        })

    if not candidates:
        return {
            "ranking_status": "UNAVAILABLE",
            "universe_label": "Tracked Companies",
            "eligible_count": 0,
            "total_tracked_equities": len(equities),
            "is_complete_market_coverage": False,
            "observation_date": None,
            "coverage_disclosure": (
                "Market-wide movers are unavailable because fewer than 2 tracked equities have valid multi-session EOD OHLCV records stored."
            ),
            "gainers": [],
            "losers": [],
            "most_active": [],
        }

    # Section 14.2: Require strict matching latest session date (and compatible prior session) across ranked movers
    max_obs_date = max(c["observation_date_obj"] for c in candidates)
    same_latest = [c for c in candidates if c["observation_date_obj"] == max_obs_date]
    prior_dates = [c["prev_date_obj"] for c in same_latest]
    canonical_prev_date = max(set(prior_dates), key=prior_dates.count) if prior_dates else None
    aligned = [
        c for c in same_latest
        if canonical_prev_date is None or c["prev_date_obj"] == canonical_prev_date
    ]
    stale_excluded_count = len(candidates) - len(aligned)
    eligible_cnt = len(aligned)

    if eligible_cnt < 2:
        clean_single = [{k: v for k, v in c.items() if k not in ("observation_date_obj", "prev_date_obj")} for c in aligned]
        return {
            "ranking_status": "INSUFFICIENT_UNIVERSE",
            "universe_label": "Tracked Companies",
            "eligible_count": eligible_cnt,
            "stale_excluded_count": stale_excluded_count,
            "total_tracked_equities": len(equities),
            "is_complete_market_coverage": False,
            "observation_date": max_obs_date.isoformat(),
            "previous_session_date": canonical_prev_date.isoformat() if canonical_prev_date else None,
            "coverage_disclosure": (
                f"Ranking disabled for market-wide movers: only {eligible_cnt} tracked equity shares the latest trading session "
                f"({max_obs_date.isoformat()}"
                + (f" vs prior {canonical_prev_date.isoformat()}" if canonical_prev_date else "")
                + (f"; {stale_excluded_count} equity excluded due to non-aligned session dates)." if stale_excluded_count else ").")
            ),
            "gainers": [],
            "losers": [],
            "most_active": clean_single if (clean_single and clean_single[0]["volume"] > 0) else [],
        }

    # Build strict rankings without mutating or inventing placeholders
    clean_rows = [{k: v for k, v in c.items() if k not in ("observation_date_obj", "prev_date_obj")} for c in aligned]
    gainers = sorted(
        [c for c in clean_rows if c["daily_return_pct"] > 0],
        key=lambda x: (-x["daily_return_pct"], x["ticker"]),
    )[:limit]
    losers = sorted(
        [c for c in clean_rows if c["daily_return_pct"] < 0],
        key=lambda x: (x["daily_return_pct"], x["ticker"]),
    )[:limit]
    most_active = sorted(
        [c for c in clean_rows if (c["volume"] or 0) > 0],
        key=lambda x: (-x["volume"], x["ticker"]),
    )[:limit]

    # Section 10 / 14.1: Without an authoritative live constituent API, never claim full NIFTY 50 market coverage.
    aligned_tickers = {str(c["ticker"]).upper() for c in aligned}
    verified_nifty_members = aligned_tickers & NIFTY50_CONSTITUENT_TICKERS
    is_full_nifty = False
    universe_lbl = "Tracked Companies"
    excl_note = (
        f" Excluded {stale_excluded_count} tracked equity(s) whose latest/prior trading session dates did not match "
        f"{max_obs_date.isoformat()}."
        if stale_excluded_count > 0
        else ""
    )
    cov_note = (
        f"Incomplete Market Coverage: ranking covers only {eligible_cnt} session-aligned tracked equity instrument(s) "
        f"({max_obs_date.isoformat()}"
        + (f" vs {canonical_prev_date.isoformat()}" if canonical_prev_date else "")
        + f") stored in PostgreSQL; authoritative live NIFTY 50 constituent feed is not connected.{excl_note}"
    )

    return {
        "ranking_status": "PARTIAL_TRACKED_UNIVERSE",
        "universe_label": universe_lbl,
        "eligible_count": eligible_cnt,
        "stale_excluded_count": stale_excluded_count,
        "verified_nifty50_count": len(verified_nifty_members),
        "constituent_source_status": "STATIC_REFERENCE_UNVERIFIED",
        "total_tracked_equities": len(equities),
        "is_complete_market_coverage": is_full_nifty,
        "observation_date": max_obs_date.isoformat(),
        "previous_session_date": canonical_prev_date.isoformat() if canonical_prev_date else None,
        "coverage_disclosure": cov_note,
        "gainers": gainers,
        "losers": losers,
        "most_active": most_active,
    }


def get_most_searched_companies(
    db: Session,
    window: str = "30d",
    limit: int = 5,
    now_utc: Optional[datetime.datetime] = None,
) -> Dict[str, Any]:
    """
    Aggregates Top 5 Most Searched equities using completed company-linked user searches
    (SearchHistory.status == 'SELECTED' and stock_id IS NOT NULL, deduplicated by search_action_id).
    Never exposes user identities or raw search rows.
    """
    win_clean = (window or "30d").strip().lower()
    if win_clean not in ("7d", "30d", "all"):
        raise ValueError(f"Unsupported most_searched window '{window}'. Allowed: 7d, 30d, all.")

    ref_utc = now_utc or datetime.datetime.now(datetime.timezone.utc)
    cutoff_dt: Optional[datetime.datetime] = None
    if win_clean == "7d":
        cutoff_dt = ref_utc - datetime.timedelta(days=7)
    elif win_clean == "30d":
        cutoff_dt = ref_utc - datetime.timedelta(days=30)

    q = (
        db.query(models.SearchHistory, models.Stock)
        .join(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
        .filter(
            models.Stock.instrument_type == "EQUITY",
            models.SearchHistory.stock_id.isnot(None),
            models.SearchHistory.status == "SELECTED",
        )
    )
    rows = q.all()

    seen_actions = set()
    counts_by_stock: Dict[int, Dict[str, Any]] = {}

    for hist, stock in rows:
        event_ts = hist.selected_at or hist.searched_at
        if event_ts and event_ts.tzinfo is None:
            event_ts = event_ts.replace(tzinfo=datetime.timezone.utc)
        if cutoff_dt and event_ts and event_ts < cutoff_dt:
            continue

        # Deduplicate duplicate retries on same search_action_id
        dedup_key = (
            ("act", hist.user_id, stock.id, hist.search_action_id.strip())
            if hist.search_action_id and hist.search_action_id.strip()
            else ("row", hist.id)
        )
        if dedup_key in seen_actions:
            continue
        seen_actions.add(dedup_key)

        if stock.id not in counts_by_stock:
            counts_by_stock[stock.id] = {
                "stock_id": stock.id,
                "ticker": stock.ticker,
                "company_name": stock.name,
                "exchange": stock.exchange,
                "completed_search_count": 0,
                "last_searched_at": event_ts,
            }
        counts_by_stock[stock.id]["completed_search_count"] += 1
        if event_ts and (
            counts_by_stock[stock.id]["last_searched_at"] is None
            or event_ts > counts_by_stock[stock.id]["last_searched_at"]
        ):
            counts_by_stock[stock.id]["last_searched_at"] = event_ts

    ranked = sorted(
        counts_by_stock.values(),
        key=lambda x: (-x["completed_search_count"], -(x["last_searched_at"].timestamp() if x["last_searched_at"] else 0.0), x["ticker"]),
    )[:limit]

    items: List[Dict[str, Any]] = []
    for entry in ranked:
        summary = market_data_collector.compute_summary(db, entry["stock_id"])
        items.append({
            "stock_id": entry["stock_id"],
            "ticker": entry["ticker"],
            "company_name": entry["company_name"],
            "exchange": entry["exchange"],
            "completed_search_count": entry["completed_search_count"],
            "latest_price": summary.get("latest_price"),
            "change_percent": summary.get("change_percent"),
            "latest_trading_date": str(summary.get("latest_trading_date")) if summary.get("latest_trading_date") else None,
        })

    return {
        "window": win_clean,
        "kpi_definition": "Completed company-linked search selections (deduplicated per search action; excludes failed/unlinked retries and workspace switches).",
        "items": items,
    }


def get_recent_explored_companies(
    db: Session,
    user_id: int,
    limit: int = 5,
) -> List[Dict[str, Any]]:
    """
    Retrieves up to 5 distinct recent companies selected by THIS authenticated user across
    SearchHistory (SELECTED) and WorkspaceSelectionEvent. Never writes artificial search rows
    or triggers external fetches.
    """
    merged_by_key: Dict[Tuple[int, str], Dict[str, Any]] = {}

    def _consider(stock: models.Stock, ts: Optional[datetime.datetime], origin: str) -> None:
        if not stock or getattr(stock, "instrument_type", "EQUITY") != "EQUITY" or not ts:
            return
        ts_utc = ts if ts.tzinfo else ts.replace(tzinfo=datetime.timezone.utc)
        key = (stock.id, (stock.exchange or "NSE").upper())
        existing = merged_by_key.get(key)
        if existing is None or ts_utc > existing["last_selected_at_dt"]:
            merged_by_key[key] = {
                "stock": stock,
                "last_selected_at_dt": ts_utc,
                "selection_origin": origin,
            }

    search_rows = (
        db.query(models.SearchHistory, models.Stock)
        .join(models.Stock, models.SearchHistory.stock_id == models.Stock.id)
        .filter(
            models.SearchHistory.user_id == user_id,
            models.SearchHistory.stock_id.isnot(None),
            models.SearchHistory.status == "SELECTED",
            models.Stock.instrument_type == "EQUITY",
        )
        .order_by(desc(models.SearchHistory.selected_at), desc(models.SearchHistory.searched_at))
        .limit(25)
        .all()
    )
    for h, st in search_rows:
        _consider(st, h.selected_at or h.searched_at, "Search Selection")

    ws_rows = (
        db.query(models.WorkspaceSelectionEvent, models.Stock)
        .join(models.Stock, models.WorkspaceSelectionEvent.stock_id == models.Stock.id)
        .filter(
            models.WorkspaceSelectionEvent.user_id == user_id,
            models.Stock.instrument_type == "EQUITY",
        )
        .order_by(desc(models.WorkspaceSelectionEvent.selected_at))
        .limit(25)
        .all()
    )
    for ev, st in ws_rows:
        label = {
            "QUICK_SELECT": "Quick Select",
            "RESEARCH_HISTORY": "Research History",
            "WATCHLIST": "Watchlist Selection",
            "COMPARE_STOCKS": "Stock Comparison",
        }.get(str(ev.source_surface or "").upper(), "Workspace Switch")
        _consider(st, ev.selected_at, label)

    ordered = sorted(
        merged_by_key.values(),
        key=lambda x: (-x["last_selected_at_dt"].timestamp(), x["stock"].ticker),
    )[:limit]

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    results: List[Dict[str, Any]] = []
    for entry in ordered:
        st = entry["stock"]
        summary = market_data_collector.compute_summary(db, st.id)
        latest_dt = summary.get("latest_trading_date")
        fresh = _evaluate_market_freshness(latest_dt, summary.get("retrieved_at"), now_utc)
        results.append({
            "stock_id": st.id,
            "ticker": st.ticker,
            "company_name": st.name,
            "exchange": st.exchange,
            "sector": st.sector,
            "latest_price": summary.get("latest_price"),
            "change_percent": summary.get("change_percent"),
            "latest_trading_date": str(latest_dt) if latest_dt else None,
            "freshness_status": fresh.get("freshness_status"),
            "last_selected_at": entry["last_selected_at_dt"].isoformat(),
            "selection_origin": entry["selection_origin"],
        })

    return results
