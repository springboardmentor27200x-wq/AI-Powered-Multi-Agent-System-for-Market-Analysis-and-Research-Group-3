
import pandas as pd


def calculate_technical_indicators(df):

    df = df.copy()

    # Check Close column
    if "Close" not in df.columns:
        raise ValueError("Close column not found in stock data")

    close = df["Close"]

    # 1. Simple Moving Average
    df["SMA_20"] = close.rolling(window=20).mean()

    # 2. Exponential Moving Average
    df["EMA_20"] = close.ewm(span=20, adjust=False).mean()

    # 3. Relative Strength Index (RSI)
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1/14, min_periods=14, adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1/14, min_periods=14, adjust=False
    ).mean()

    rs = avg_gain / avg_loss

    df["RSI"] = 100 - (100 / (1 + rs))

    # Handle zero losses
    df.loc[avg_loss == 0, "RSI"] = 100

    # 4. MACD
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()

    df["MACD"] = ema_12 - ema_26

    df["MACD_Signal"] = df["MACD"].ewm(
        span=9, adjust=False
    ).mean()

    df["MACD_Histogram"] = (
        df["MACD"] - df["MACD_Signal"]
    )

    return df
