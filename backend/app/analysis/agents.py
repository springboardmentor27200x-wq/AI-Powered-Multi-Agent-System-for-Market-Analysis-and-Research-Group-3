from app.analysis.calculations import fundamental_ratios, risk_metrics, technical_indicators


def fundamental_agent(info: dict) -> dict:
    result = fundamental_ratios(info)
    available = sum(value is not None for value in result["ratios"].values())
    return {"agent_name": "fundamental", "status": "completed" if available == 3 else "partial",
            "data": result, "limitations": result["limitations"]}


def fundamental_unavailable_agent(reason: str) -> dict:
    result = fundamental_ratios({})
    return {"agent_name": "fundamental", "status": "unavailable", "data": result,
            "limitations": [reason]}


def technical_agent(closes, visible_from=None) -> dict:
    result = technical_indicators(closes)
    if visible_from is not None:
        visible_start = visible_from.isoformat() if hasattr(visible_from, "isoformat") else str(visible_from)
        result["series"] = {
            name: [point for point in series if point["date"] >= visible_start]
            for name, series in result["series"].items()
        }
    if result["latest"]["macd_signal"] is None:
        status = "partial"
    else:
        status = "completed"
    limits = [] if status == "completed" else ["Some indicators need more daily observations and are returned as null until their lookback is met."]
    return {"agent_name": "technical", "status": status, "data": result, "limitations": limits}


def risk_agent(closes) -> dict:
    result = risk_metrics(closes)
    status = "completed" if result["observations"] > 1 else "partial"
    limits = [] if status == "completed" else ["At least three valid closing prices are needed for sample volatility."]
    return {"agent_name": "risk", "status": status, "data": result, "limitations": limits}


def news_agent(symbol: str, news_result: dict | None = None, unavailable_reason: str | None = None) -> dict:
    if unavailable_reason:
        return {
            "agent_name": "news",
            "status": "unavailable",
            "data": {"symbol": symbol, "articles": [], "article_count": 0,
                     "mean_entity_sentiment": None, "sentiment_observations": 0, "window_days": 7},
            "limitations": [unavailable_reason],
        }

    articles = (news_result or {}).get("articles", [])
    sentiment_values = [article["sentiment"] for article in articles if article.get("sentiment") is not None]
    return {
        "agent_name": "news",
        "status": "completed" if articles else "partial",
        "data": {"symbol": symbol, "articles": articles, "article_count": len(articles),
                 "mean_entity_sentiment": sum(sentiment_values) / len(sentiment_values) if sentiment_values else None,
                 "sentiment_observations": len(sentiment_values),
                 "window_days": (news_result or {}).get("window_days", 7)},
        "limitations": [] if sentiment_values else ["No provider entity-sentiment observations were available."],
    }
