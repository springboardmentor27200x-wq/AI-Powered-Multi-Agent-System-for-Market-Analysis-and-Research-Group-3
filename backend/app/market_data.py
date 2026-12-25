import html
from math import isfinite
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Optional
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

import yfinance as yf

MAX_NEWS_ARTICLES = 5


class MarketDataError(Exception):
    pass


def search_stocks(query: str, limit: int = 10) -> list[dict]:
    cleaned_query = query.strip()
    if not cleaned_query:
        return []
    try:
        search = yf.Search(
            cleaned_query,
            max_results=limit,
            news_count=0,
            lists_count=0,
            include_cb=False,
            include_nav_links=False,
            timeout=10,
        )
    except Exception as error:
        raise MarketDataError("Stock search is temporarily unavailable") from error

    results = []
    seen_symbols = set()
    for quote_result in getattr(search, "quotes", []) or []:
        if not isinstance(quote_result, dict):
            continue
        symbol = quote_result.get("symbol")
        name = (
            quote_result.get("longname")
            or quote_result.get("shortname")
            or quote_result.get("name")
        )
        quote_type = quote_result.get("quoteType")
        if (
            not isinstance(symbol, str)
            or not re.fullmatch(r"[A-Za-z0-9.^=-]{1,15}", symbol)
            or not isinstance(name, str)
            or not name.strip()
            or quote_type != "EQUITY"
            or symbol.upper() in seen_symbols
        ):
            continue
        seen_symbols.add(symbol.upper())
        results.append(
            {
                "symbol": symbol.upper(),
                "name": name.strip(),
                "exchange": quote_result.get("exchange")
                or quote_result.get("exchDisp"),
                "quote_type": quote_type,
            }
        )
        if len(results) >= limit:
            break
    return results


def fetch_market_data(symbol: str) -> dict:
    ticker = yf.Ticker(symbol)
    warnings = []
    try:
        history = ticker.history(period="1y", interval="1d", auto_adjust=True)
    except Exception as error:
        raise MarketDataError(f"Unable to load price history for {symbol}") from error
    if history.empty or "Close" not in history.columns:
        raise MarketDataError(f"No price history is available for {symbol}")

    try:
        info = ticker.info
        if not isinstance(info, dict):
            info = {}
            warnings.append("Company fundamental data was returned in an invalid format.")
    except Exception as error:
        info = {}
        warnings.append(f"Company fundamental data is unavailable: {type(error).__name__}.")

    try:
        news = [_normalize_news(item) for item in ticker.news]
        news = [item for item in news if item is not None]
        news_source = "Yahoo Finance"
    except Exception as error:
        news = []
        news_source = ""
        yahoo_news_error = f"Yahoo Finance news is unavailable: {type(error).__name__}."
    else:
        yahoo_news_error = ""
    if not news:
        try:
            news = _fetch_google_news(symbol)
            news_source = "Google News"
        except Exception as error:
            warnings.append(
                f"Google News fallback is unavailable: {type(error).__name__}."
            )
            news_source = "Unavailable"
        if yahoo_news_error:
            warnings.append(yahoo_news_error)

    history = history.sort_index()
    seen_dates = set()
    keep_indices = []
    for index in range(len(history) - 1, -1, -1):
        timestamp = history.index[index]
        trading_date = (
            timestamp.date() if hasattr(timestamp, "date") else str(timestamp)[:10]
        )
        if trading_date not in seen_dates:
            seen_dates.add(trading_date)
            keep_indices.append(index)
    if len(keep_indices) != len(history):
        history = history.iloc[list(reversed(keep_indices))]
        warnings.append("Duplicate price dates were removed from provider data.")
    valid_closes = history["Close"].map(
        lambda value: (
            (close := _finite_or_none(value)) is not None and close > 0
        )
    )
    if not valid_closes.all():
        warnings.append("Missing, non-finite, or non-positive closing prices were removed.")
        history = history[valid_closes]
    if history.empty:
        raise MarketDataError(f"No valid closing prices are available for {symbol}")

    dates = [timestamp.date().isoformat() for timestamp in history.index]
    closes = [float(value) for value in history["Close"].tolist()]
    volumes = []
    ohlc = []
    missing_ohlc = False
    missing_volume = "Volume" not in history.columns
    invalid_ohlc = False
    invalid_volume = False
    for _, row in history.iterrows():
        volume = _finite_or_none(row.get("Volume")) if "Volume" in history.columns else None
        if volume is None:
            missing_volume = True
        if volume is not None and volume < 0:
            volume = None
            invalid_volume = True
        volumes.append(volume)

        values = {
            field.lower(): _finite_or_none(row.get(field))
            for field in ("Open", "High", "Low")
        }
        available_ohlc = [values[key] for key in ("open", "high", "low")]
        if any(value is None for value in available_ohlc):
            values = {"open": None, "high": None, "low": None}
            missing_ohlc = True
        else:
            open_price = values["open"]
            high_price = values["high"]
            low_price = values["low"]
            close_price = float(row["Close"])
            if (
                low_price <= 0
                or high_price < max(open_price, close_price)
                or low_price > min(open_price, close_price)
            ):
                values = {"open": None, "high": None, "low": None}
                invalid_ohlc = True
        ohlc.append(values)
    if invalid_volume:
        warnings.append("Negative trading-volume values were excluded.")
    if missing_volume:
        warnings.append("Trading-volume history is missing or incomplete.")
    if invalid_ohlc:
        warnings.append("Inconsistent OHLC values were excluded from chart data.")
    if missing_ohlc:
        warnings.append("Missing or non-finite OHLC values were excluded from chart data.")
    try:
        benchmark_history = yf.Ticker("SPY").history(
            period="1y", interval="1d", auto_adjust=True
        )
    except Exception as error:
        benchmark_history = None
        warnings.append(f"SPY benchmark history is unavailable: {type(error).__name__}.")
    benchmark_dates = []
    benchmark_closes = []
    if benchmark_history is not None and not benchmark_history.empty:
        benchmark_history = benchmark_history.dropna(subset=["Close"])
        benchmark_history = benchmark_history[
            benchmark_history["Close"].map(lambda value: isfinite(float(value)))
        ]
        benchmark_dates = [
            timestamp.date().isoformat() for timestamp in benchmark_history.index
        ]
        benchmark_closes = [float(value) for value in benchmark_history["Close"]]
    try:
        financial_history = _extract_financial_history(ticker.financials)
    except Exception as error:
        financial_history = []
        warnings.append(
            f"Historical financial statements are unavailable: {type(error).__name__}."
        )
    if not financial_history:
        warnings.append("The provider returned no annual financial statement history.")

    news = _latest_news(_deduplicate_news(news))
    latest_price_date = dates[-1]
    latest_date = datetime.fromisoformat(latest_price_date).date()
    if (datetime.now(timezone.utc).date() - latest_date).days > 7:
        warnings.append(
            f"The latest available price history is dated {latest_price_date} and may be stale."
        )
    return {
        "symbol": symbol,
        "name": info.get("longName") or info.get("shortName") or symbol,
        "currency": info.get("currency") or "USD",
        "exchange": info.get("fullExchangeName") or info.get("exchange") or "",
        "sector": info.get("sector"),
        "industry": info.get("industry"),
        "website": info.get("website"),
        "description": info.get("longBusinessSummary"),
        "price": closes[-1],
        "previous_close": closes[-2] if len(closes) > 1 else closes[-1],
        "market_cap": _finite_or_none(info.get("marketCap")),
        "dates": dates,
        "closes": closes,
        "volumes": volumes,
        "ohlc": ohlc,
        "benchmark_closes": benchmark_closes,
        "benchmark_dates": benchmark_dates,
        "info": info,
        "financial_history": financial_history,
        "news": news,
        "news_source": news_source,
        "data_warnings": warnings,
        "news_unavailable": not news,
        "latest_price_date": latest_price_date,
        "as_of": datetime.now(timezone.utc).isoformat(),
    }


def _normalize_news(item: dict) -> Optional[dict]:
    if not isinstance(item, dict):
        return None
    content = item.get("content") or item
    if not isinstance(content, dict):
        return None
    title = content.get("title")
    canonical_url = content.get("canonicalUrl") or {}
    click_through_url = content.get("clickThroughUrl") or {}
    if not isinstance(canonical_url, dict):
        canonical_url = {}
    if not isinstance(click_through_url, dict):
        click_through_url = {}
    url = (
        canonical_url.get("url")
        or click_through_url.get("url")
        or content.get("link")
    )
    if (
        not isinstance(title, str)
        or not title.strip()
        or not isinstance(url, str)
        or urlsplit(url).scheme not in {"http", "https"}
        or not urlsplit(url).netloc
    ):
        return None

    published = content.get("pubDate")
    if isinstance(published, str) and published:
        try:
            published_at = datetime.fromisoformat(published.replace("Z", "+00:00"))
        except (TypeError, ValueError):
            published_at = None
    else:
        published_at = None
    if published_at is None:
        timestamp = content.get("providerPublishTime") or item.get("providerPublishTime")
        if isinstance(timestamp, (int, float)):
            try:
                published_at = datetime.fromtimestamp(timestamp, timezone.utc)
            except (OverflowError, OSError, ValueError):
                published_at = None
    if published_at is None:
        return None
    if published_at.tzinfo is None:
        published_at = published_at.replace(tzinfo=timezone.utc)

    provider = content.get("provider") or {}
    if not isinstance(provider, dict):
        provider = {}
    summary = content.get("summary")
    return {
        "title": title,
        "url": url,
        "source": provider.get("displayName")
        or content.get("publisher")
        or "Yahoo Finance",
        "published_at": published_at.astimezone(timezone.utc).isoformat(),
        "summary": summary if isinstance(summary, str) else None,
    }


def _fetch_google_news(symbol: str) -> list[dict]:
    query = quote(f"{symbol} stock")
    url = (
        "https://news.google.com/rss/search"
        f"?q={query}&hl=en-US&gl=US&ceid=US:en"
    )
    request = Request(url, headers={"User-Agent": "stockResearch/1.0"})
    with urlopen(request, timeout=12) as response:
        root = ET.fromstring(response.read())

    articles = []
    for item in root.findall(".//item"):
        title = item.findtext("title")
        link = item.findtext("link")
        published_text = item.findtext("pubDate")
        if not title or not link or not published_text:
            continue
        try:
            published_at = parsedate_to_datetime(published_text)
        except (TypeError, ValueError, OverflowError):
            continue
        source_element = item.find("source")
        summary = item.findtext("description")
        articles.append(
            {
                "title": title,
                "url": link,
                "source": (
                    source_element.text
                    if source_element is not None and source_element.text
                    else "Google News"
                ),
                "published_at": published_at.astimezone(timezone.utc).isoformat(),
                "summary": re.sub(r"<[^>]+>", " ", html.unescape(summary or "")).strip()
                or None,
            }
        )
    return _deduplicate_news(articles)


def _deduplicate_news(articles: list[dict]) -> list[dict]:
    unique = []
    seen_urls = set()
    seen_titles = set()
    for article in articles:
        url = article.get("url", "").strip().rstrip("/").lower()
        title = " ".join(article.get("title", "").lower().split())
        if (url and url in seen_urls) or (title and title in seen_titles):
            continue
        if url:
            seen_urls.add(url)
        if title:
            seen_titles.add(title)
        unique.append(article)
    return unique


def _latest_news(articles: list[dict]) -> list[dict]:
    return sorted(
        articles,
        key=lambda article: article.get("published_at", ""),
        reverse=True,
    )[:MAX_NEWS_ARTICLES]


def _extract_financial_history(frame) -> list[dict]:
    if frame is None or frame.empty:
        return []

    def amount(row_name: str, column) -> Optional[float]:
        if row_name not in frame.index:
            return None
        value = frame.at[row_name, column]
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if number == number and abs(number) != float("inf") else None

    periods = []
    for period in frame.columns:
        period_date = period.date().isoformat() if hasattr(period, "date") else str(period)
        periods.append(
            {
                "period_ended": period_date,
                "revenue": amount("Total Revenue", period),
                "net_income": amount("Net Income", period),
                "operating_income": amount("Operating Income", period),
            }
        )
    return periods


def _finite_or_none(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None
