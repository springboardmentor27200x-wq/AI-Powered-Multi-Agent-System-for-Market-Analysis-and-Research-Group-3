
import yfinance as yf
from datetime import datetime, timezone


def analyze_sentiment(text):

    text = text.lower()

    positive_words = [
        "profit", "growth", "gain", "surge",
        "positive", "strong", "success",
        "increase", "record", "rise"
    ]

    negative_words = [
        "loss", "decline", "fall", "crash",
        "negative", "weak", "drop",
        "decrease", "debt", "risk"
    ]

    positive = sum(text.count(word) for word in positive_words)
    negative = sum(text.count(word) for word in negative_words)

    if positive > negative:
        return "Positive"
    elif negative > positive:
        return "Negative"
    else:
        return "Neutral"


def get_stock_news(symbol):

    try:
        stock = yf.Ticker(symbol)
        news_data = stock.news

        news_list = []

        for item in news_data[:10]:

            content = item.get("content", item)

            title = content.get("title", "No title")
            summary = content.get("summary", "")

            canonical_url = content.get("canonicalUrl", {})
            link = canonical_url.get("url", content.get("link", ""))

            pub_date = content.get(
                "pubDate",
                content.get("providerPublishTime")
            )

            if isinstance(pub_date, (int, float)):
                publication_date = datetime.fromtimestamp(
                    pub_date, timezone.utc
                ).isoformat()
            else:
                publication_date = pub_date

            text = title + " " + summary

            sentiment = analyze_sentiment(text)

            news_list.append({
                "title": title,
                "summary": summary,
                "sentiment": sentiment,
                "publication_date": publication_date,
                "source_link": link
            })

        return {
            "agent": "News and Sentiment Agent",
            "status": "success",
            "symbol": symbol,
            "total_news": len(news_list),
            "news": news_list
        }

    except Exception as e:

        return {
            "agent": "News and Sentiment Agent",
            "status": "error",
            "symbol": symbol,
            "message": str(e),
            "news": []
        }
