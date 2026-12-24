
import math
import pandas as pd
import numpy as np


def calculate_risk_metrics(prices: list[dict]) -> dict:
    """
    Calculate historical risk metrics from OHLCV data.

    Metrics:
    - Daily returns
    - Annualized volatility
    - Maximum drawdown
    - Value at Risk (VaR)
    - Risk classification
    """

    if not prices:
        raise ValueError("No historical price data was provided.")

    df = pd.DataFrame(prices)

    if "close" not in df.columns:
        raise ValueError("Price data must contain a close column.")

    df["close"] = pd.to_numeric(
        df["close"],
        errors="coerce",
    )

    df = df.dropna(subset=["close"])
    df = df.sort_values("date")

    if len(df) < 2:
        raise ValueError(
            "At least two closing prices are required."
        )

    close = df["close"]

    if not np.isfinite(close).all() or (close <= 0).any():
        raise ValueError("Closing prices must be finite and positive.")

    # Calculate daily percentage returns.
    returns = close.pct_change().dropna()

    if len(returns) < 2:
        raise ValueError(
            "Insufficient return data for risk analysis."
        )

    # Annualized volatility (assuming daily observations).
    daily_volatility = returns.std(ddof=1)

    annualized_volatility = (
        daily_volatility * math.sqrt(252) * 100
    )

    # Calculate maximum drawdown.
    running_max = close.cummax()
    drawdowns = (close / running_max) - 1

    maximum_drawdown = drawdowns.min() * 100

    # Historical 95% Value at Risk.
    var_95 = -np.percentile(returns, 5) * 100

    # Average daily return.
    average_daily_return = returns.mean() * 100

    # Risk classification based on annualized volatility.
    if annualized_volatility < 15:
        risk_level = "Low"
    elif annualized_volatility < 30:
        risk_level = "Medium"
    else:
        risk_level = "High"

    return {
        "interval": "1d",
        "annualized_volatility": round(
            float(annualized_volatility), 2
        ),
        "maximum_drawdown": round(
            float(maximum_drawdown), 2
        ),
        "value_at_risk_95": round(
            float(var_95), 2
        ),
        "average_daily_return": round(
            float(average_daily_return), 4
        ),
        "risk_level": risk_level,
        "data_points": len(df),
        "return_observations": len(returns),
    }
