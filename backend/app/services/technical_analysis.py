
import pandas as pd


def calculate_technical_indicators(prices: list[dict]) -> dict:
    """
    Calculate technical indicators from historical OHLCV price data.

    Expected input:
    [
        {
            "date": "...",
            "open": 100,
            "high": 105,
            "low": 98,
            "close": 102,
            "volume": 100000
        }
    ]
    """

    if not prices:
        raise ValueError("No historical price data was provided.")

    df = pd.DataFrame(prices)

    required_columns = {"date", "close"}

    if not required_columns.issubset(df.columns):
        raise ValueError("Price data must contain date and close columns.")

    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"]).sort_values("date")

    if len(df) < 2:
        raise ValueError("At least two closing prices are required.")

    close = df["close"]

    # Simple Moving Averages
    df["sma_20"] = close.rolling(window=20).mean()
    df["sma_50"] = close.rolling(window=50).mean()

    # Exponential Moving Average
    df["ema_20"] = close.ewm(span=20, adjust=False).mean()

    # Relative Strength Index (RSI)
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    average_gain = gain.ewm(
        alpha=1 / 14,
        min_periods=14,
        adjust=False,
    ).mean()

    average_loss = loss.ewm(
        alpha=1 / 14,
        min_periods=14,
        adjust=False,
    ).mean()

    rs = average_gain / average_loss

    df["rsi_14"] = 100 - (100 / (1 + rs))

    # MACD
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()

    df["macd"] = ema_12 - ema_26
    df["macd_signal"] = df["macd"].ewm(
        span=9,
        adjust=False,
    ).mean()

    df["macd_histogram"] = (
        df["macd"] - df["macd_signal"]
    )

    latest = df.iloc[-1]

    def safe_number(value):
        if pd.isna(value):
            return None

        return round(float(value), 4)

    latest_close = safe_number(latest["close"])
    sma_20 = safe_number(latest["sma_20"])
    sma_50 = safe_number(latest["sma_50"])
    ema_20 = safe_number(latest["ema_20"])
    rsi_14 = safe_number(latest["rsi_14"])
    macd = safe_number(latest["macd"])
    macd_signal = safe_number(latest["macd_signal"])
    macd_histogram = safe_number(latest["macd_histogram"])

    # Basic trend interpretation
    if sma_20 is None:
        trend = "Insufficient data"
    elif latest_close > sma_20:
        trend = "Above 20-period SMA"
    elif latest_close < sma_20:
        trend = "Below 20-period SMA"
    else:
        trend = "At 20-period SMA"

    # RSI interpretation
    if rsi_14 is None:
        rsi_signal = "Insufficient data"
    elif rsi_14 >= 70:
        rsi_signal = "Potentially overbought"
    elif rsi_14 <= 30:
        rsi_signal = "Potentially oversold"
    else:
        rsi_signal = "Neutral RSI range"

    return {
        "latest_close": latest_close,
        "sma_20": sma_20,
        "sma_50": sma_50,
        "ema_20": ema_20,
        "rsi_14": rsi_14,
        "rsi_signal": rsi_signal,
        "macd": macd,
        "macd_signal": macd_signal,
        "macd_histogram": macd_histogram,
        "trend": trend,
        "data_points": len(df),
    }
