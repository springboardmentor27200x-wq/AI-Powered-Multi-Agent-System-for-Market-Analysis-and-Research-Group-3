import requests
from datetime import date, timedelta
from app.core.config import FINNHUB_API_KEY, FINNHUB_BASE_URL
import yfinance as yf
from datetime import datetime

def get_market_news(category: str = "general") -> list:
    """
    Fetch financial market news from Finnhub.
    """

    if not FINNHUB_API_KEY:
        raise ValueError("Finnhub API key is not configured.")

    url = f"{FINNHUB_BASE_URL}/news"

    params = {
        "category": category,
        "token": FINNHUB_API_KEY
    }

    response = requests.get(
        url,
        params=params,
        timeout=20
    )

    response.raise_for_status()

    articles = response.json()

    if not isinstance(articles, list):
        raise ValueError("Unexpected response from Finnhub.")

    news = []

    for article in articles:
        news.append({
            "headline": article.get("headline"),
            "summary": article.get("summary"),
            "source": article.get("source"),
            "url": article.get("url"),
            "published_at": article.get("datetime"),
            "related_symbols": article.get("related", "")
        })

    return news
def get_company_news(ticker: str, days: int = 7) -> list:
    """
    Fetch recent company-specific news from Finnhub.
    """

    if not FINNHUB_API_KEY:
        raise ValueError("Finnhub API key is not configured.")

    symbol = ticker.upper().split(".")[0]

    end_date = date.today()
    start_date = end_date - timedelta(days=days)

    response = requests.get(
        f"{FINNHUB_BASE_URL}/company-news",
        params={
            "symbol": symbol,
            "from": start_date.isoformat(),
            "to": end_date.isoformat(),
            "token": FINNHUB_API_KEY
        },
        timeout=20
    )

    response.raise_for_status()

    articles = response.json()

    if not isinstance(articles, list):
        raise ValueError("Unexpected company-news response.")

    return [
        {
            "headline": article.get("headline"),
            "summary": article.get("summary"),
            "source": article.get("source"),
            "url": article.get("url"),
            "published_at": article.get("datetime"),
            "related_symbols": article.get("related", "")
        }
        for article in articles
    ]


def get_yahoo_company_news(ticker: str) -> list:
    """
    Fetch company-related news from Yahoo Finance.
    """

    articles = yf.Ticker(ticker).news

    news = []

    for article in articles:
        content = article.get("content", {})

        provider = content.get("provider") or {}
        canonical_url = content.get("canonicalUrl") or {}

        published_at = content.get("pubDate")

        timestamp = None

        if published_at:
            timestamp = datetime.fromisoformat(
                published_at.replace("Z", "+00:00")
            ).timestamp()

        news.append({
            "headline": content.get("title"),
            "summary": content.get("summary"),
            "source": provider.get("displayName"),
            "url": canonical_url.get("url"),
            "published_at": timestamp,
            "related_symbols": ticker.upper()
        })

    return news