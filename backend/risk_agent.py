
import pandas as pd
import numpy as np


def analyze_stock_risk(df):

    if "Close" not in df.columns:
        raise ValueError("Close column not found")

    close = pd.to_numeric(df["Close"], errors="coerce").dropna()

    if len(close) < 2:
        raise ValueError("At least 2 valid closing prices are required")

    # 1. Daily Returns
    daily_returns = close.pct_change().dropna()

    # 2. Annualized Volatility
    volatility = daily_returns.std() * np.sqrt(252) * 100

    # 3. Maximum Drawdown
    cumulative_max = close.cummax()

    drawdown = (close - cumulative_max) / cumulative_max

    max_drawdown = abs(drawdown.min()) * 100

    # 4. Risk Classification
    if volatility < 15:
        risk_level = "Low"
    elif volatility < 30:
        risk_level = "Moderate"
    else:
        risk_level = "High"

    return {
        "agent": "Risk Analysis Agent",
        "status": "success",
        "metrics": {
            "annualized_volatility_percent": round(float(volatility), 2),
            "maximum_drawdown_percent": round(float(max_drawdown), 2),
            "average_daily_return_percent": round(
                float(daily_returns.mean() * 100), 4
            ),
            "risk_level": risk_level
        }
    }
