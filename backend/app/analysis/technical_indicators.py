import pandas as pd


def calculate_technical_indicators(data: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate SMA, EMA, RSI and MACD using historical closing prices.
    """

    if data.empty:
        raise ValueError("Stock data is empty")

    if "close" not in data.columns:
        raise ValueError("Closing price column is missing")

    result = data.copy()

    close = pd.to_numeric(result["close"], errors="coerce")

    if close.isna().any() or (close <= 0).any():
        raise ValueError("Closing prices must be valid positive numbers")

    # Simple Moving Averages
    result["sma_20"] = close.rolling(window=20).mean()
    result["sma_50"] = close.rolling(window=50).mean()

    # Exponential Moving Averages
    result["ema_12"] = close.ewm(
        span=12,
        adjust=False,
        min_periods=12
    ).mean()

    result["ema_26"] = close.ewm(
        span=26,
        adjust=False,
        min_periods=26
    ).mean()

    # Relative Strength Index (RSI)
    delta = close.diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    average_gain = gain.ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    average_loss = loss.ewm(
        alpha=1/14,
        adjust=False,
        min_periods=14
    ).mean()

    relative_strength = average_gain / average_loss

    rsi = 100 - (100 / (1 + relative_strength))

    # Handle cases with no price losses or no price movement
    rsi = rsi.mask(
        (average_loss == 0) & (average_gain > 0),
        100
    )

    rsi = rsi.mask(
        (average_loss == 0) & (average_gain == 0),
        50
    )

    result["rsi_14"] = rsi

    # Moving Average Convergence Divergence (MACD)
    ema_12 = close.ewm(
        span=12,
        adjust=False,
        min_periods=12
    ).mean()

    ema_26 = close.ewm(
        span=26,
        adjust=False,
        min_periods=26
    ).mean()

    result["macd"] = ema_12 - ema_26

    result["macd_signal"] = result["macd"].ewm(
        span=9,
        adjust=False,
        min_periods=9
    ).mean()

    result["macd_histogram"] = (
        result["macd"] - result["macd_signal"]
    )

    return result
