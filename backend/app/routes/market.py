import logging
from threading import Lock
from time import monotonic

import yfinance as yf
from fastapi import APIRouter, Depends

from app.db.models import User
from app.dependencies import get_current_user
from app.services.provider_cache import load_snapshot, save_snapshot

router = APIRouter()
logger = logging.getLogger(__name__)
CACHE_TTL_SECONDS = 300
_cache_lock = Lock()
_cached_overview = None
_cached_at = 0.0

# NSE Indices constituent CSV as published 28 October 2026.
NIFTY_50 = [
    ("Adani Enterprises", "ADANIENT"), ("Adani Ports", "ADANIPORTS"),
    ("Apollo Hospitals", "APOLLOHOSP"), ("Asian Paints", "ASIANPAINT"),
    ("Axis Bank", "AXISBANK"), ("BSE", "BSE"), ("Bajaj Auto", "BAJAJ-AUTO"),
    ("Bajaj Finance", "BAJFINANCE"), ("Bajaj Finserv", "BAJAJFINSV"),
    ("Bharat Electronics", "BEL"), ("Bharti Airtel", "BHARTIARTL"),
    ("Cipla", "CIPLA"), ("Coal India", "COALINDIA"),
    ("Dr. Reddy's Laboratories", "DRREDDY"), ("Eicher Motors", "EICHERMOT"),
    ("Eternal", "ETERNAL"), ("Grasim Industries", "GRASIM"),
    ("HCL Technologies", "HCLTECH"), ("HDFC Bank", "HDFCBANK"),
    ("HDFC Life Insurance", "HDFCLIFE"), ("Hindalco Industries", "HINDALCO"),
    ("Hindustan Unilever", "HINDUNILVR"), ("ICICI Bank", "ICICIBANK"),
    ("ITC", "ITC"), ("Infosys", "INFY"), ("InterGlobe Aviation", "INDIGO"),
    ("JSW Steel", "JSWSTEEL"), ("Jio Financial Services", "JIOFIN"),
    ("Kotak Mahindra Bank", "KOTAKBANK"), ("Larsen & Toubro", "LT"),
    ("Mahindra & Mahindra", "M&M"), ("Maruti Suzuki India", "MARUTI"),
    ("Max Healthcare", "MAXHEALTH"), ("NTPC", "NTPC"),
    ("Nestle India", "NESTLEIND"), ("ONGC", "ONGC"),
    ("Power Grid", "POWERGRID"), ("Reliance Industries", "RELIANCE"),
    ("SBI Life Insurance", "SBILIFE"), ("Shriram Finance", "SHRIRAMFIN"),
    ("State Bank of India", "SBIN"), ("Sun Pharmaceutical", "SUNPHARMA"),
    ("TCS", "TCS"), ("Tata Consumer Products", "TATACONSUM"),
    ("Tata Motors Passenger Vehicles", "TMPV"), ("Tata Steel", "TATASTEEL"),
    ("Tech Mahindra", "TECHM"), ("Titan Company", "TITAN"),
    ("Trent", "TRENT"), ("UltraTech Cement", "ULTRACEMCO"),
]
INDEXES = [
    ("Nifty 50", "^NSEI"), ("Sensex", "^BSESN"),
    ("Nifty Bank", "^NSEBANK"), ("India VIX", "^INDIAVIX"),
]


def _quote_from_history(history, symbol):
    try:
        if history is None or history.empty:
            return None
        prices = history[symbol] if symbol in history.columns.get_level_values(0) else None
        if prices is None and symbol in history.columns.get_level_values(-1):
            prices = history.xs(symbol, axis=1, level=-1)
        if prices is None:
            return None
        prices = prices.dropna(subset=["Close"])
        if prices.empty:
            return None
        latest = float(prices["Close"].iloc[-1])
        previous = float(prices["Close"].iloc[-2]) if len(prices) > 1 else None
        change = latest - previous if previous is not None else None
        return {
            "price": latest,
            "change": change,
            "change_percent": (change / previous * 100) if change is not None and previous else None,
            "as_of": prices.index[-1].date().isoformat(),
        }
    except (KeyError, AttributeError, IndexError, TypeError, ValueError):
        return None


def _fetch_overview():
    # Fetch the small index set separately so one bad constituent batch cannot
    # make Sensex and Nifty unavailable. Fetch constituents in bounded batches
    # to reduce Yahoo throttling and oversized responses.
    histories_by_symbol = {}
    index_symbols = [symbol for _, symbol in INDEXES]
    batches = [index_symbols] + [
        [f"{symbol}.NS" for _, symbol in NIFTY_50[index:index + 10]]
        for index in range(0, len(NIFTY_50), 10)
    ]
    for batch in batches:
        try:
            history = yf.download(
                tickers=" ".join(batch), period="5d", interval="1d", group_by="ticker",
                auto_adjust=False, actions=False, threads=False, progress=False, timeout=20,
            )
            if history is not None and not history.empty:
                for symbol in batch:
                    quote = _quote_from_history(history, symbol)
                    if quote:
                        histories_by_symbol[symbol] = quote
        except Exception as exc:
            logger.warning("Yahoo Finance market batch failed for %s symbols (%s)", len(batch), type(exc).__name__)
    stocks = []
    indexes = []
    for name, symbol in NIFTY_50:
        yf_symbol = f"{symbol}.NS"
        quote = histories_by_symbol.get(yf_symbol)
        stocks.append({"name": name, "symbol": yf_symbol, **(quote or {})})
    for name, symbol in INDEXES:
        quote = histories_by_symbol.get(symbol)
        indexes.append({"name": name, "symbol": symbol, **(quote or {})})
    return {"indexes": indexes, "nifty50": stocks, "source": "Yahoo Finance via yfinance", "delayed": True,
            "available": any("price" in quote for quote in indexes + stocks)}


@router.get("/overview")
def get_market_overview(current_user: User = Depends(get_current_user)):
    global _cached_overview, _cached_at
    with _cache_lock:
        if _cached_overview is not None and monotonic() - _cached_at < CACHE_TTL_SECONDS:
            return _cached_overview
        fresh = _fetch_overview()
        if fresh.get("available"):
            _cached_overview = fresh
            save_snapshot("market_overview", "default", fresh)
        elif _cached_overview is not None:
            fresh = {**_cached_overview, "stale": True,
                     "message": "Showing the last available market snapshot because the provider refresh failed."}
        else:
            snapshot = load_snapshot("market_overview", "default")
            if snapshot:
                fresh, fetched_at = snapshot
                fresh = {**fresh, "stale": True, "retrieved_at": fetched_at.isoformat(),
                         "message": "Showing the last successful market snapshot because the provider refresh failed."}
        _cached_at = monotonic()
        return fresh
