
from datetime import date, timedelta

from app.agents.state import ResearchState
from app.services.market_data import get_historical_data
from app.services.risk_analysis import calculate_risk_metrics


def risk_agent(state: ResearchState) -> dict:
    """Analyze historical stock-price risk."""

    symbol = state.get("symbol", "").strip().upper()

    try:
        end = state.get("end") or date.today().isoformat()
        start = state.get("start") or (
            date.today() - timedelta(days=365)
        ).isoformat()

        interval = "1d"  # Risk metrics use daily returns.

        # Retrieve historical OHLCV data.
        history = get_historical_data(
            symbol=symbol,
            start=start,
            end=end,
            interval=interval,
        )

        if not history:
            raise ValueError("No historical price data found.")

        # Pass the original list of dictionaries.
        # Do not convert it into a DataFrame here.
        result = calculate_risk_metrics(history)

        return {
            "risk_result": result,
            "completed_agents": ["risk"],
            "status": "risk_completed",
        }

    except Exception as exc:
        return {
            "failed_agents": ["risk"],
            "errors": [
                f"Risk Agent failed for {symbol}: {str(exc)}"
            ],
            "status": "risk_failed",
        }
