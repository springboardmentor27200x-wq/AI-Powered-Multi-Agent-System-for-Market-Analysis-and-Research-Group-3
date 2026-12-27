
from unittest.mock import patch
import math
import pandas as pd
import pytest

from app.agents.risk_agent import generate_risk_analysis


@patch("app.agents.risk_agent.get_stock_history")
def test_risk_analysis(mock_history):

    mock_history.return_value = pd.DataFrame({
        "close": [100, 102, 101, 104, 106]
    })

    result = generate_risk_analysis("RELIANCE.NS")

    assert result["ticker"] == "RELIANCE.NS"
    assert result["records_analyzed"] == 5
    assert result["daily_returns_count"] == 4
    assert result["annualized_volatility_percent"] >= 0
    assert result["maximum_drawdown_percent"] <= 0
    assert result["sharpe_ratio"] is not None
    assert result["status"] == "completed"


@patch("app.agents.risk_agent.get_stock_history")
def test_insufficient_data(mock_history):

    mock_history.return_value = pd.DataFrame({
        "close": [100]
    })

    with pytest.raises(ValueError):
        generate_risk_analysis("RELIANCE.NS")


@patch("app.agents.risk_agent.get_stock_history")
def test_independent_risk_calculations(mock_history):

    # Sample historical closing prices
    close_prices = pd.Series([100, 102, 101, 104, 106])

    mock_history.return_value = pd.DataFrame({
        "close": close_prices
    })

    result = generate_risk_analysis("RELIANCE.NS")

    # Independently calculate daily returns
    daily_returns = close_prices.pct_change().dropna()

    # Independently calculate annualized volatility
    daily_volatility = daily_returns.std(ddof=1)

    expected_volatility = (
        daily_volatility * math.sqrt(252) * 100
    )

    # Independently calculate annualized return
    expected_return = (
    (
        close_prices.iloc[-1] / close_prices.iloc[0]
    ) ** (252 / len(daily_returns)) - 1
) * 100
    # Independently calculate maximum drawdown
    running_max = close_prices.cummax()

    drawdowns = (
        close_prices / running_max
    ) - 1

    expected_drawdown = drawdowns.min() * 100

    # Independently calculate Sharpe ratio
    expected_sharpe = (
        daily_returns.mean() / daily_volatility
    ) * math.sqrt(252)

    # Validate all calculated metrics
    assert result["annualized_volatility_percent"] == pytest.approx(
        round(expected_volatility, 2)
    )

    assert result["annualized_return_percent"] == pytest.approx(
        round(expected_return, 2)
    )

    assert result["maximum_drawdown_percent"] == pytest.approx(
        round(expected_drawdown, 2)
    )

    assert result["sharpe_ratio"] == pytest.approx(
        round(expected_sharpe, 4)
    )

    assert result["status"] == "completed"
