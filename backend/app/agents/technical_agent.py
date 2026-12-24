
from datetime import date, timedelta

from app.agents.state import ResearchState
from app.services.market_data import get_historical_data
from app.services.technical_analysis import (
    calculate_technical_indicators,
)


def technical_agent(state: ResearchState) -> dict:
    """
    Technical Analysis Agent.

    Retrieves historical stock prices and calculates
    technical indicators such as SMA, EMA, RSI, and MACD.
    """

    symbol = state.get("symbol", "").strip().upper()

    if not symbol:
        return {
            "failed_agents": ["technical"],
            "errors": ["Technical Agent: Stock symbol is missing."],
        }

    start = state.get("start") or (
        date.today() - timedelta(days=365)
    ).isoformat()

    end = state.get("end") or date.today().isoformat()

    interval = state.get("interval", "1d")

    try:
        # Step 1: Retrieve historical stock prices
        prices = get_historical_data(
            symbol=symbol,
            start=start,
            end=end,
            interval=interval,
        )

        if not prices:
            raise ValueError(
                f"No historical data found for {symbol}."
            )

        # Step 2: Calculate technical indicators
        result = calculate_technical_indicators(prices)

        # Step 3: Return results to shared workflow state
        return {
            "technical_result": {
                "symbol": symbol,
                **result,
            },
            "completed_agents": ["technical"],
            "status": "technical_completed",
        }

    except Exception as exc:
        return {
            "failed_agents": ["technical"],
            "errors": [
                f"Technical Agent failed for {symbol}: {exc}"
            ],
            "status": "technical_failed",
        }
