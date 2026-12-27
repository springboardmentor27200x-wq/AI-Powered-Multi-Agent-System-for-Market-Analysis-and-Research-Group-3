from app.services.stock_service import get_stock_history
from app.analysis.technical_indicators import calculate_technical_indicators


def generate_technical_analysis(ticker: str, period: str = "1y") -> dict:
    """
    Technical Analysis Agent.
    Calculates technical indicators and generates observations.
    """

    data = get_stock_history(ticker, period)

    if data is None or data.empty:
        raise ValueError("No historical stock data available.")

    analyzed_data = calculate_technical_indicators(data)

    latest = analyzed_data.iloc[-1]

    indicators = {
        "sma_20": latest.get("sma_20"),
        "sma_50": latest.get("sma_50"),
        "ema_12": latest.get("ema_12"),
        "ema_26": latest.get("ema_26"),
        "rsi_14": latest.get("rsi_14"),
        "macd": latest.get("macd"),
        "macd_signal": latest.get("macd_signal"),
        "macd_histogram": latest.get("macd_histogram")
    }

    indicators = {
        key: round(float(value), 4)
        if value is not None and not __import__("pandas").isna(value)
        else None
        for key, value in indicators.items()
    }

    observations = []

    # Moving average analysis
    sma_20 = indicators["sma_20"]
    sma_50 = indicators["sma_50"]

    if sma_20 is not None and sma_50 is not None:
        if sma_20 > sma_50:
            observations.append(
                "The 20-day SMA is above the 50-day SMA, indicating a positive moving-average trend."
            )
        elif sma_20 < sma_50:
            observations.append(
                "The 20-day SMA is below the 50-day SMA, indicating a negative moving-average trend."
            )
        else:
            observations.append(
                "The 20-day and 50-day SMAs are equal."
            )
    else:
        observations.append(
            "Moving-average trend cannot be determined due to insufficient data."
        )

    # RSI analysis
    rsi = indicators["rsi_14"]

    if rsi is not None:
        if rsi >= 70:
            observations.append("RSI indicates potentially overbought conditions.")
        elif rsi <= 30:
            observations.append("RSI indicates potentially oversold conditions.")
        else:
            observations.append("RSI is in the neutral range.")
    else:
        observations.append("RSI is unavailable.")

    # MACD analysis
    macd = indicators["macd"]
    signal = indicators["macd_signal"]

    if macd is not None and signal is not None:
        if macd > signal:
            observations.append("MACD is above its signal line, indicating positive momentum.")
        elif macd < signal:
            observations.append("MACD is below its signal line, indicating negative momentum.")
        else:
            observations.append("MACD and signal line are equal.")
    else:
        observations.append("MACD momentum cannot be determined.")

    return {
        "agent_name": "Technical Analysis Agent",
        "ticker": ticker.upper(),
        "period": period,
        "latest_close": round(float(latest["close"]), 4),
        "indicators": indicators,
        "observations": observations,
        "records_analyzed": len(analyzed_data),
        "source": "Yahoo Finance",
        "status": "completed"
    }
