
import math
import pandas as pd

from app.services.stock_service import get_stock_history


TRADING_DAYS = 252


def generate_risk_analysis(
    ticker: str,
    period: str = "1y",
    risk_free_rate: float = 0.0
) -> dict:
    """
    Risk Analysis Agent.

    Calculates daily returns, annualized volatility,
    maximum drawdown, and Sharpe ratio.
    """

    ticker = ticker.upper()

    data = get_stock_history(ticker, period)

    if "close" not in data.columns:
        raise ValueError("Closing price data is unavailable.")

    close_prices = pd.to_numeric(
        data["close"],
        errors="coerce"
    ).dropna()

    if len(close_prices) < 2:
        raise ValueError(
            "At least two valid closing prices are required."
        )

    if (close_prices <= 0).any():
        raise ValueError("Closing prices must be positive.")

    daily_returns = close_prices.pct_change().dropna()

    if daily_returns.empty:
        raise ValueError("Unable to calculate daily returns.")

    average_daily_return = daily_returns.mean()
    daily_volatility = daily_returns.std(ddof=1)

    annualized_volatility = (
        daily_volatility * math.sqrt(TRADING_DAYS)
    )

    annualized_return = (
    (close_prices.iloc[-1] / close_prices.iloc[0])
    ** (TRADING_DAYS / len(daily_returns))
) - 1
    running_max = close_prices.cummax()

    drawdowns = (close_prices / running_max) - 1

    maximum_drawdown = drawdowns.min()

    if daily_volatility == 0 or pd.isna(daily_volatility):
        sharpe_ratio = None
    else:
        daily_risk_free_rate = (
            (1 + risk_free_rate) ** (1 / TRADING_DAYS)
        ) - 1

        excess_returns = daily_returns - daily_risk_free_rate

        sharpe_ratio = (
            excess_returns.mean() / daily_volatility
        ) * math.sqrt(TRADING_DAYS)

    volatility_percent = annualized_volatility * 100

    if volatility_percent < 15:
        risk_level = "Low"
    elif volatility_percent < 30:
        risk_level = "Moderate"
    else:
        risk_level = "High"

    observations = [
        f"Annualized volatility is {volatility_percent:.2f}%.",
        f"Maximum drawdown is {abs(maximum_drawdown) * 100:.2f}%.",
        (
            f"Overall volatility-based risk level is {risk_level}."
        )
    ]

    return {
        "agent_name": "Risk Analysis Agent",
        "ticker": ticker,
        "period": period,
        "records_analyzed": len(close_prices),
        "daily_returns_count": len(daily_returns),
        "annualized_return_percent": round(
            annualized_return * 100, 2
        ),
        "annualized_volatility_percent": round(
            volatility_percent, 2
        ),
        "maximum_drawdown_percent": round(
            maximum_drawdown * 100, 2
        ),
        "sharpe_ratio": (
            round(sharpe_ratio, 4)
            if sharpe_ratio is not None else None
        ),
        "risk_free_rate": risk_free_rate,
        "risk_level": risk_level,
        "observations": observations,
        "source": "Yahoo Finance",
        "status": "completed"
    }
