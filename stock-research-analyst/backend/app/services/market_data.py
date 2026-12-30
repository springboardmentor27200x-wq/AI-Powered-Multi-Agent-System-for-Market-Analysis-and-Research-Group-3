"""Market data providers and the service that wraps them.

The rest of the app talks to `MarketDataService`, which depends only on the
`MarketDataProvider` protocol. Yahoo Finance (via yfinance) is the default
provider; tests inject a fake one, and another API can be swapped in later.
"""
from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

import pandas as pd

from app.services.validation import ValidationResult, validate_ohlcv

log = logging.getLogger(__name__)

MARKETS = ("NSE", "BSE", "US")
_SUFFIX = {"NSE": ".NS", "BSE": ".BO", "US": ""}
_TICKER_RE = re.compile(r"^[A-Z0-9&\-\.\^]{1,24}$")


class ProviderError(Exception):
    """The upstream data provider failed or timed out."""


class SymbolNotFoundError(Exception):
    """The provider has no data for this symbol."""


# ---------------------------------------------------------------- tickers
def normalize_ticker(symbol: str, market: str) -> str:
    """Return the provider symbol for a market, e.g. ('reliance','NSE') -> 'RELIANCE.NS'."""
    if market not in _SUFFIX:
        raise ValueError(f"Unsupported market '{market}'. Use one of {', '.join(MARKETS)}.")
    s = symbol.strip().upper()
    if s in ("^NSEI", "^BSESN", "^NSEBANK"):  # market indices take no suffix
        return s
    if market in ("NSE", "BSE"):
        s = re.sub(r"\.(NS|BO)$", "", s)  # the selected market decides the suffix
    if not s or not _TICKER_RE.match(s):
        raise ValueError(f"'{symbol}' is not a valid ticker symbol.")
    s = s + _SUFFIX[market]
    if not _TICKER_RE.match(s):
        raise ValueError(f"'{symbol}' is not a valid ticker symbol.")
    return s


def market_of(symbol: str) -> str:
    s = symbol.upper()
    if s.endswith(".NS"):
        return "NSE"
    if s.endswith(".BO"):
        return "BSE"
    return "US"


# ---------------------------------------------------------------- data types
@dataclass
class SearchHit:
    symbol: str
    name: str
    exchange: str | None
    quote_type: str | None = None


@dataclass
class RawHistory:
    data: pd.DataFrame
    currency: str | None
    source_url: str


class MarketDataProvider(Protocol):
    name: str

    def search(self, query: str, market: str) -> list[SearchHit]: ...
    def history(self, symbol: str, period: str, interval: str) -> RawHistory: ...
    def profile(self, symbol: str) -> dict: ...
    def financials(self, symbol: str) -> dict: ...


# ---------------------------------------------------------------- yfinance
# Offline fallback so search still works if the live lookup is rate-limited.
_POPULAR = [
    ("RELIANCE.NS", "Reliance Industries Ltd"), ("TCS.NS", "Tata Consultancy Services Ltd"),
    ("INFY.NS", "Infosys Ltd"), ("HDFCBANK.NS", "HDFC Bank Ltd"),
    ("ICICIBANK.NS", "ICICI Bank Ltd"), ("SBIN.NS", "State Bank of India"),
    ("BHARTIARTL.NS", "Bharti Airtel Ltd"), ("ITC.NS", "ITC Ltd"),
    ("LT.NS", "Larsen & Toubro Ltd"), ("WIPRO.NS", "Wipro Ltd"),
    ("HINDUNILVR.NS", "Hindustan Unilever Ltd"), ("TATAMOTORS.NS", "Tata Motors Ltd"),
    ("AAPL", "Apple Inc."), ("MSFT", "Microsoft Corporation"), ("GOOGL", "Alphabet Inc."),
    ("AMZN", "Amazon.com, Inc."), ("NVDA", "NVIDIA Corporation"), ("TSLA", "Tesla, Inc."),
    ("META", "Meta Platforms, Inc."), ("JPM", "JPMorgan Chase & Co."),
]
_US_EXCHANGES = {"NMS", "NGM", "NCM", "NYQ", "ASE", "PCX", "BTS", "NASDAQ", "NYSE"}


def _fallback_search(query: str, market: str) -> list[SearchHit]:
    q = query.strip().upper()
    hits = []
    for sym, name in _POPULAR:
        if market_of(sym) != market and not (market == "BSE" and market_of(sym) == "NSE"):
            continue
        if q in sym or q in name.upper():
            if market == "BSE":
                sym = sym.replace(".NS", ".BO")
            hits.append(SearchHit(sym, name, market))
    return hits


class YFinanceProvider:
    name = "Yahoo Finance (yfinance)"

    def search(self, query: str, market: str) -> list[SearchHit]:
        import yfinance as yf

        try:
            quotes = yf.Search(query, max_results=20, news_count=0).quotes
        except Exception as exc:  # network, rate limit, or library change
            log.warning("yfinance search failed (%s); using fallback list", exc)
            return _fallback_search(query, market)

        hits: list[SearchHit] = []
        for q in quotes:
            sym = q.get("symbol")
            qtype = q.get("quoteType")
            if not sym or qtype not in ("EQUITY", "ETF"):
                continue
            if market == "US":
                if "." in sym and q.get("exchange") not in _US_EXCHANGES:
                    continue
            elif market_of(sym) != market:
                continue
            hits.append(SearchHit(
                symbol=sym,
                name=q.get("longname") or q.get("shortname") or sym,
                exchange=q.get("exchDisp") or q.get("exchange"),
                quote_type=qtype,
            ))
        return hits or _fallback_search(query, market)

    def history(self, symbol: str, period: str, interval: str) -> RawHistory:
        import yfinance as yf

        try:
            ticker = yf.Ticker(symbol)
            df = ticker.history(period=period, interval=interval, auto_adjust=False, actions=False)
        except Exception as exc:
            raise ProviderError(f"Could not fetch prices for {symbol}: {exc}") from exc
        if df is None or df.empty:
            raise SymbolNotFoundError(f"No price data found for '{symbol}'.")
        currency = None
        try:
            currency = ticker.history_metadata.get("currency")
        except Exception:
            pass
        return RawHistory(df, currency, f"https://finance.yahoo.com/quote/{symbol}")

    def profile(self, symbol: str) -> dict:
        import yfinance as yf

        try:
            info = yf.Ticker(symbol).info or {}
        except Exception as exc:
            raise ProviderError(f"Could not fetch profile for {symbol}: {exc}") from exc
        if not info or not (info.get("longName") or info.get("shortName")):
            raise SymbolNotFoundError(f"No company profile found for '{symbol}'.")
        summary = info.get("longBusinessSummary")
        return {
            "symbol": symbol,
            "name": info.get("longName") or info.get("shortName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "exchange": info.get("fullExchangeName") or info.get("exchange"),
            "currency": info.get("currency"),
            "country": info.get("country"),
            "website": info.get("website"),
            "market_cap": info.get("marketCap"),
            "summary": summary[:1200] if summary else None,
        }


    def financials(self, symbol: str) -> dict:
        """Annual income statement + balance sheet as plain dicts (Milestone 2).

        Returns {"periods": [{fiscal_year, revenue, ...}], "currency", "company_name",
        "source_url"}. Row labels are Yahoo's and occasionally change, so each field
        tries a few aliases and is left None (never guessed) when absent.
        """
        import yfinance as yf

        try:
            t = yf.Ticker(symbol)
            income, balance = t.financials, t.balance_sheet
            info = t.info or {}
        except Exception as exc:
            raise ProviderError(f"Could not fetch financial statements for {symbol}: {exc}") from exc
        if income is None or income.empty:
            raise SymbolNotFoundError(f"No financial statements found for '{symbol}'.")

        def pick(frame, col, *labels):
            if frame is None or frame.empty or col not in frame.columns:
                return None
            for label in labels:
                if label in frame.index:
                    v = frame.at[label, col]
                    if pd.notna(v):
                        return float(v)
            return None

        periods = []
        for col in income.columns:
            interest = pick(income, col, "Interest Expense", "Interest Expense Non Operating")
            periods.append({
                "fiscal_year": int(pd.Timestamp(col).year),
                "revenue": pick(income, col, "Total Revenue", "Operating Revenue"),
                "operating_income": pick(income, col, "Operating Income", "Total Operating Income As Reported"),
                "net_income": pick(income, col, "Net Income", "Net Income Common Stockholders"),
                "interest_expense": abs(interest) if interest is not None else None,
                "eps": pick(income, col, "Diluted EPS", "Basic EPS"),
                "total_assets": pick(balance, col, "Total Assets"),
                "total_debt": pick(balance, col, "Total Debt"),
                "total_equity": pick(balance, col, "Stockholders Equity", "Common Stock Equity"),
                "current_assets": pick(balance, col, "Current Assets"),
                "current_liabilities": pick(balance, col, "Current Liabilities"),
                "shares_outstanding": pick(balance, col, "Ordinary Shares Number", "Share Issued"),
            })
        return {
            "periods": periods,
            "currency": info.get("financialCurrency"),
            "company_name": info.get("longName") or info.get("shortName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "source_url": f"https://finance.yahoo.com/quote/{symbol}/financials",
        }


# ---------------------------------------------------------------- service
@dataclass
class HistoryResult:
    ticker: str
    market: str
    period: str
    interval: str
    currency: str | None
    validation: ValidationResult
    provider: str
    source_url: str
    retrieved_at: datetime
    content_hash: str


class MarketDataService:
    """Fetch -> validate -> fingerprint, with a small in-memory TTL cache."""

    def __init__(self, provider: MarketDataProvider, cache_ttl: int = 300):
        self.provider = provider
        self.cache_ttl = cache_ttl
        self._cache: dict[tuple, tuple[float, HistoryResult]] = {}
        self._fin_cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def search(self, query: str, market: str) -> list[SearchHit]:
        if market not in MARKETS:
            raise ValueError(f"Unsupported market '{market}'.")
        q = query.strip()
        if len(q) < 1:
            return []
        return self.provider.search(q, market)

    def profile(self, ticker: str, market: str) -> dict:
        return self.provider.profile(normalize_ticker(ticker, market))

    def collect_history(self, ticker: str, market: str, period: str, interval: str) -> HistoryResult:
        symbol = normalize_ticker(ticker, market)
        key = (symbol, period, interval)
        now = time.monotonic()
        with self._lock:
            cached = self._cache.get(key)
            if cached and now - cached[0] < self.cache_ttl:
                return cached[1]

        raw = self.provider.history(symbol, period, interval)
        validation = validate_ohlcv(raw.data, interval)
        content_hash = hashlib.sha256(validation.data.round(6).to_csv().encode()).hexdigest()
        result = HistoryResult(
            ticker=symbol, market=market, period=period, interval=interval,
            currency=raw.currency, validation=validation, provider=self.provider.name,
            source_url=raw.source_url, retrieved_at=datetime.now(timezone.utc),
            content_hash=content_hash,
        )
        with self._lock:
            self._cache[key] = (now, result)
        return result

    def financials(self, ticker: str, market: str) -> dict:
        """Annual statements (cached longer than prices: they change quarterly at most)."""
        symbol = normalize_ticker(ticker, market)
        now = time.monotonic()
        ttl = max(self.cache_ttl, 3600)
        with self._lock:
            cached = self._fin_cache.get(symbol)
            if cached and now - cached[0] < ttl:
                return cached[1]
        data = self.provider.financials(symbol)
        data = {**data, "symbol": symbol, "retrieved_at": datetime.now(timezone.utc)}
        with self._lock:
            self._fin_cache[symbol] = (now, data)
        return data
