
def generate_recommendation(technical, fundamental, risk, news):

    score = 0
    details = {}

    # 1. Technical Analysis
    technical_analysis = technical.get("analysis", {}) if isinstance(technical, dict) else {}

    bullish = 0
    bearish = 0

    for key, value in technical_analysis.items():
        value = str(value).lower()

        if "bullish" in value or "positive" in value:
            bullish += 1
        elif "bearish" in value or "negative" in value:
            bearish += 1

    if bullish > bearish:
        score += 2
        details["technical"] = "Bullish"
    elif bearish > bullish:
        score -= 2
        details["technical"] = "Bearish"
    else:
        details["technical"] = "Neutral"

    # 2. Fundamental Analysis
    fundamental_analysis = fundamental.get("analysis", {}) if isinstance(fundamental, dict) else {}

    positive = 0
    negative = 0

    for value in fundamental_analysis.values():
        value = str(value).lower()

        if "strong" in value or "good" in value or "high profit" in value or "low debt" in value:
            positive += 1
        elif "low liquidity" in value or "high debt" in value or "low profitability" in value or "low profit" in value:
            negative += 1

    if positive > negative:
        score += 1
        details["fundamental"] = "Positive"
    elif negative > positive:
        score -= 1
        details["fundamental"] = "Negative"
    else:
        details["fundamental"] = "Neutral"

    # 3. Risk Analysis
    risk_metrics = risk.get("metrics", {}) if isinstance(risk, dict) else {}
    risk_level = str(risk_metrics.get("risk_level", "")).lower()

    if risk_level == "low":
        score += 1
        details["risk"] = "Low Risk"
    elif risk_level == "moderate":
        details["risk"] = "Moderate Risk"
    elif risk_level == "high":
        score -= 1
        details["risk"] = "High Risk"
    else:
        details["risk"] = "Unavailable"

    # 4. News Sentiment
    news_items = news.get("news", []) if isinstance(news, dict) else []

    positive_news = sum(
        1 for item in news_items
        if str(item.get("sentiment", "")).lower() == "positive"
    )

    negative_news = sum(
        1 for item in news_items
        if str(item.get("sentiment", "")).lower() == "negative"
    )

    if positive_news > negative_news:
        score += 1
        details["news"] = "Positive"
    elif negative_news > positive_news:
        score -= 1
        details["news"] = "Negative"
    else:
        details["news"] = "Neutral"

    # 5. Final Recommendation
    if score >= 2:
        recommendation = "BUY"
    elif score <= -2:
        recommendation = "SELL"
    else:
        recommendation = "HOLD"

    return {
        "recommendation": recommendation,
        "score": score,
        "details": details,
        "message": "Recommendation generated using multi-agent analysis"
    }

