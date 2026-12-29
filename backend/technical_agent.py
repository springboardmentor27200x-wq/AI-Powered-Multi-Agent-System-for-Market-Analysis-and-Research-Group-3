
def analyze_technical_indicators(df):

    latest = df.iloc[-1]

    analysis = {}

    # SMA Analysis
    if latest["Close"] > latest["SMA_20"]:
        analysis["SMA"] = "Bullish Trend"
    else:
        analysis["SMA"] = "Bearish Trend"

    # EMA Analysis
    if latest["Close"] > latest["EMA_20"]:
        analysis["EMA"] = "Positive Trend"
    else:
        analysis["EMA"] = "Negative Trend"

    # RSI Analysis
    rsi = latest["RSI"]

    if rsi >= 70:
        analysis["RSI"] = "Overbought"
    elif rsi <= 30:
        analysis["RSI"] = "Oversold"
    else:
        analysis["RSI"] = "Neutral"

    # MACD Analysis
    if latest["MACD"] > latest["MACD_Signal"]:
        analysis["MACD"] = "Bullish Signal"
    else:
        analysis["MACD"] = "Bearish Signal"

    return {
        "agent": "Technical Analysis Agent",
        "status": "success",
        "analysis": analysis
    }
