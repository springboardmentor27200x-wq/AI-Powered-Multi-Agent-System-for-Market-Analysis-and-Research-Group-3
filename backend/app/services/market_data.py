
from datetime import date
from typing import Any

import pandas as pd
import yfinance as yf


# Intervals supported by this project.
SUPPORTED_INTERVALS = {
    "1d",
    "5d",
    "1wk",
    "1mo",
    "3mo",
}


def search_stocks(query: str, limit: int = 10) -> list[dict[str, Any]]:
    """
    Search Yahoo Finance for companies and stock symbols.

    Example:
        search_stocks("Apple")
        search_stocks("TCS")
    """
    query = query.strip()

    if not query:
        raise ValueError("Search query cannot be empty.")

    if query.upper() == "DEMO":
        return [dict(symbol="DEMO", company_name="Demo Labs (synthetic)",
                     exchange="Simulation", quote_type="EQUITY")]

    try:
        search_result = yf.Search(
            query,
            max_results=limit,
            news_count=0,
        )

        quotes = search_result.quotes or []

        results = []

        for quote in quotes:
            results.append(
                {
                    "symbol": quote.get("symbol"),
                    "company_name": (
                        quote.get("longname")
                        or quote.get("shortname")
                        or quote.get("symbol")
                    ),
                    "exchange": quote.get("exchange"),
                    "quote_type": quote.get("quoteType"),
                }
            )

        return results

    except Exception as exc:
        raise RuntimeError(
            f"Unable to search stocks: {exc}"
        ) from exc


def get_historical_data(
    symbol: str,
    start: date | str,
    end: date | str,
    interval: str = "1d",
) -> list[dict[str, Any]]:
    """
    Retrieve historical OHLCV data for a stock.

    Note:
        Yahoo Finance treats the end date as exclusive.
        For example, end=2025-01-01 excludes January 1, 2025.
    """
    symbol = symbol.strip().upper()

    # Convert string dates into date objects when necessary.
    if isinstance(start, str):
        start = date.fromisoformat(start)

    if isinstance(end, str):
        end = date.fromisoformat(end)

    if not symbol:
        raise ValueError("Stock symbol cannot be empty.")

    if start >= end:
        raise ValueError("Start date must be earlier than end date.")

    if interval not in SUPPORTED_INTERVALS:
        raise ValueError(
            f"Unsupported interval '{interval}'. "
            f"Choose one of: {', '.join(sorted(SUPPORTED_INTERVALS))}"
        )

    if symbol == "DEMO":
        from math import sin

        dates = pd.bdate_range(start, end, inclusive="left")
        stride = {"1d": 1, "5d": 5, "1wk": 5, "1mo": 21, "3mo": 63}[interval]
        rows = []
        for day in dates[::stride]:
            n = day.toordinal()
            price = round(100 + 8*sin(n/24) + 2*sin(n/3), 2)
            rows.append(dict(date=day.isoformat(), open=price-0.5, high=price+1,
                             low=price-1, close=price, volume=100000+n%5000))
        return rows

    try:
        ticker = yf.Ticker(symbol)

        history = ticker.history(
            start=start.isoformat(),
            end=end.isoformat(),
            interval=interval,
            auto_adjust=False,
            actions=False,
        )

        if history.empty:
            return []

        # Remove rows that do not contain usable market prices.
        history = history.dropna(
            subset=["Open", "High", "Low", "Close"]
        )

        results = []

        for timestamp, row in history.iterrows():
            if pd.Timestamp(timestamp).date() >= end:
                continue
            results.append(
                {
                    "date": pd.Timestamp(timestamp).isoformat(),
                    "open": float(row["Open"]),
                    "high": float(row["High"]),
                    "low": float(row["Low"]),
                    "close": float(row["Close"]),
                    "volume": (
                        int(row["Volume"])
                        if pd.notna(row["Volume"])
                        else None
                    ),
                }
            )

        return results

    except Exception as exc:
        raise RuntimeError(
            f"Unable to retrieve historical data for {symbol}: {exc}"
        ) from exc
