
from app.agents.state import ResearchState
from app.services.fundamental_analysis import (
    get_fundamental_analysis,
)


def fundamental_agent(state: ResearchState) -> dict:
    """
    Fundamental Analysis Agent.

    Retrieves company financial information and stores
    the results in the shared ResearchState.
    """

    symbol = state.get("symbol", "").strip().upper()

    if not symbol:
        return {
            "failed_agents": ["fundamental"],
            "errors": [
                "Fundamental Agent: Stock symbol is missing."
            ],
            "status": "fundamental_failed",
        }

    try:
        # Step 1: Retrieve company financial information
        result = get_fundamental_analysis(symbol)

        # Step 2: Save results in shared workflow state
        return {
            "fundamental_result": result,
            "completed_agents": ["fundamental"],
            "status": "fundamental_completed",
        }

    except Exception as exc:
        return {
            "failed_agents": ["fundamental"],
            "errors": [
                f"Fundamental Agent failed for {symbol}: {exc}"
            ],
            "status": "fundamental_failed",
        }
