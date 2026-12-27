import re
from datetime import datetime, timezone

from app.services.news_service import (
    get_market_news,
    get_yahoo_company_news
)


POSITIVE_WORDS = {
    "growth", "profit", "profits", "surge", "gain", "gains",
    "positive", "strong", "upgrade", "beat", "rise", "rises",
    "increase", "success", "bullish", "expansion", "recovery",
    "outperform", "rally", "rallies", "breakthrough", "approval",
    "improvement", "improved", "partnership"
}

NEGATIVE_WORDS = {
    "loss", "losses", "fall", "falls", "decline", "drop",
    "negative", "weak", "crash", "downgrade", "miss",
    "risk", "lawsuit", "warning", "bearish", "investigation",
    "fraud", "slump", "plunge", "penalty", "fine", "default",
    "bankruptcy", "recession", "layoffs", "dispute"
}

POSITIVE_PHRASES = {
    "revenue growth",
    "profit growth",
    "strong earnings",
    "beats expectations",
    "exceeds expectations",
    "record revenue",
    "record profit",
    "record profits",
    "net profit rises",
    "shares rise",
    "shares surge",
    "stock rallies",
    "debt reduction",
    "reduces debt",
    "debt free",
    "margin improvement"
}

NEGATIVE_PHRASES = {
    "revenue decline",
    "profit decline",
    "net loss",
    "misses expectations",
    "below expectations",
    "weak earnings",
    "shares fall",
    "shares plunge",
    "stock crashes",
    "debt burden",
    "rising debt",
    "legal dispute",
    "gas dispute",
    "financial penalty",
    "regulatory investigation",
    "cuts jobs",
    "missed estimates"
}

MARKET_KEYWORDS = {
    "stock", "stocks", "market", "markets", "shares",
    "investor", "investors", "economy", "economic",
    "inflation", "interest rates", "bank", "banks",
    "nifty", "sensex", "revenue", "earnings",
    "oil", "crude", "currency", "trade", "commodity",
    "commodities", "forex", "financial", "finance",
    "equity", "equities", "bond", "bonds",
    "recession", "gdp", "central bank"
}


def normalize_text(text: str) -> str:
    """Convert text into lowercase searchable words."""

    words = re.findall(
        r"[a-z]+(?:'[a-z]+)?",
        (text or "").lower()
    )

    return " ".join(words)


def classify_sentiment(text: str) -> dict:
    """
    Classify financial news using words and phrases.
    """

    normalized = normalize_text(text)
    words = set(normalized.split())

    positive_count = len(words & POSITIVE_WORDS)
    negative_count = len(words & NEGATIVE_WORDS)

    for phrase in POSITIVE_PHRASES:
        if phrase in normalized:
            positive_count += 2

    for phrase in NEGATIVE_PHRASES:
        if phrase in normalized:
            negative_count += 2

    if positive_count > negative_count:
        sentiment = "positive"
    elif negative_count > positive_count:
        sentiment = "negative"
    else:
        sentiment = "neutral"

    return {
        "sentiment": sentiment,
        "positive_score": positive_count,
        "negative_score": negative_count
    }


def is_relevant_company_article(
    article: dict,
    ticker: str,
    company_name: str = None
) -> bool:
    """Check whether an article mentions the company."""

    headline = article.get("headline") or ""
    summary = article.get("summary") or ""

    base_ticker = ticker.split(".")[0]

    headline_lower = headline.lower()
    search_text = normalize_text(
        f"{headline} {summary}"
    )

    if re.search(
        rf"\b{re.escape(base_ticker.lower())}\b",
        headline_lower
    ):
        return True

    if not company_name:
        return False

    clean_name = re.sub(
        r"\b(limited|ltd|inc|corp|corporation)\b\.?",
        "",
        company_name.lower()
    ).strip()

    clean_name = normalize_text(clean_name)

    return bool(
        clean_name
        and clean_name in search_text
    )


def is_financial_market_article(
    article: dict
) -> bool:
    """Filter unrelated general news."""

    text = normalize_text(
        f"{article.get('headline') or ''} "
        f"{article.get('summary') or ''}"
    )

    return any(
        re.search(
            rf"\b{re.escape(keyword)}\b",
            text
        )
        for keyword in MARKET_KEYWORDS
    )


def process_article(article: dict) -> dict:
    """Convert an article into the agent output format."""

    headline = article.get("headline") or ""
    summary = article.get("summary") or ""

    sentiment = classify_sentiment(
        f"{headline} {summary}"
    )

    timestamp = article.get("published_at")

    published_date = (
        datetime.fromtimestamp(
            timestamp,
            tz=timezone.utc
        ).isoformat()
        if timestamp else None
    )

    return {
        "headline": headline,
        "summary": summary,
        "source": article.get("source"),
        "url": article.get("url"),
        "published_at": published_date,
        **sentiment
    }


def remove_duplicates(articles: list) -> list:
    """Remove repeated URLs and headlines."""

    unique_articles = []
    seen_urls = set()
    seen_headlines = set()

    for article in articles:
        url = article.get("url")
        headline = normalize_text(
            article.get("headline") or ""
        )

        if url and url in seen_urls:
            continue

        if headline and headline in seen_headlines:
            continue

        if url:
            seen_urls.add(url)

        if headline:
            seen_headlines.add(headline)

        unique_articles.append(article)

    return unique_articles


def count_sentiments(articles: list) -> dict:
    """Count positive, negative and neutral articles."""

    counts = {
        "positive": 0,
        "negative": 0,
        "neutral": 0
    }

    for article in articles:
        sentiment = article.get("sentiment")

        if sentiment in counts:
            counts[sentiment] += 1

    return counts


def analyze_news(
    ticker: str,
    company_name: str = None
) -> dict:
    """
    News and Sentiment Agent.

    Uses Finnhub for financial market news and
    Yahoo Finance for relevant company news.
    """

    ticker = ticker.upper()

    base_ticker = ticker.split(".")[0]

    articles = get_market_news()

    company_news = []
    market_news = []

    # Process Finnhub market news.
    for article in articles:

        related = article.get(
            "related_symbols"
        ) or ""

        related_symbols = {
            symbol.strip().upper()
            for symbol in related.split(",")
            if symbol.strip()
        }

        is_company_news = (
            ticker in related_symbols
            or base_ticker in related_symbols
            or is_relevant_company_article(
                article,
                ticker,
                company_name
            )
        )

        if is_company_news:
            company_news.append(
                process_article(article)
            )

        elif is_financial_market_article(article):
            market_news.append(
                process_article(article)
            )

    # Fetch Yahoo Finance company news.
    try:
        yahoo_articles = get_yahoo_company_news(
            ticker
        )

        for article in yahoo_articles:

            if is_relevant_company_article(
                article,
                ticker,
                company_name
            ):
                company_news.append(
                    process_article(article)
                )

    except Exception:
        # Keep available Finnhub results.
        pass

    company_news = remove_duplicates(company_news)
    market_news = remove_duplicates(market_news)

    return {
        "agent_name": "News and Sentiment Agent",
        "ticker": ticker,
        "company_news_count": len(company_news),
        "market_news_count": len(market_news),
        "company_sentiment": count_sentiments(
            company_news
        ),
        "market_sentiment": count_sentiments(
            market_news
        ),
        "company_news": company_news,
        "market_news": market_news,
        "sentiment_method": (
            "Rule-based financial keyword "
            "and phrase classification"
        ),
        "status": "completed"
    }