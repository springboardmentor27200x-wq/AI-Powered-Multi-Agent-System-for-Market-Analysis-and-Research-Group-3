
def generate_recommendation(technical, fundamental, risk, news):

    score = 0

    # Technical analysis
    if isinstance(technical, dict):
        text = str(technical).lower()

        if "bullish" in text or "positive" in text:
            score += 1
        elif "bearish" in text or "negative" in text:
            score -= 1

    # Fundamental analysis
    if isinstance(fundamental, dict):
        text = str(fundamental).lower()

        if "good" in text or "strong" in text:
            score += 1
        elif "poor" in text or "weak" in text:
            score -= 1

    # Risk analysis
    if isinstance(risk, dict):
        text = str(risk).lower()

        if "low" in text:
            score += 1
        elif "high" in text:
            score -= 1

    # News analysis
    if isinstance(news, dict):
        text = str(news).lower()

        if "positive" in text:
            score += 1
        elif "negative" in text:
            score -= 1

    if score >= 2:
        recommendation = "BUY"
    elif score <= -2:
        recommendation = "SELL"
    else:
        recommendation = "HOLD"

    return {
        "recommendation": recommendation,
        "score": score,
        "message": "Recommendation generated from multi-agent analysis"
    }
