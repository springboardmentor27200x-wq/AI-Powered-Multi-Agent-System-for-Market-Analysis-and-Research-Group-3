
from datetime import date, timedelta

from langgraph.graph import StateGraph, START, END

from app.agents.state import ResearchState
from app.agents.fundamental_agent import fundamental_agent
from app.agents.technical_agent import technical_agent
from app.agents.news_agent import news_agent
from app.agents.risk_agent import risk_agent
from app.agents.report_agent import report_agent


def supervisor_agent(state: ResearchState) -> dict:
    """Validate and initialize the stock research workflow."""

    symbol = state.get("symbol", "").strip().upper()

    if not symbol:
        return {
            "status": "validation_failed",
            "errors": ["Supervisor: Stock symbol is required."],
        }

    try:
        end = state.get("end") or (date.today() + timedelta(days=1)).isoformat()
        start = state.get("start") or (
            date.fromisoformat(end) - timedelta(days=365)
        ).isoformat()

        start_date = date.fromisoformat(start)
        end_date = date.fromisoformat(end)

        if start_date >= end_date:
            raise ValueError(
                "Start date must be earlier than end date."
            )

        return {
            "symbol": symbol,
            "start": start,
            "end": end,
            "interval": state.get("interval") or "1d",
            "status": "research_started",
        }

    except Exception as exc:
        return {
            "status": "validation_failed",
            "errors": [
                f"Supervisor validation error: {str(exc)}"
            ],
        }


def route_after_supervisor(state: ResearchState) -> str:
    """Decide whether research should begin."""

    if state.get("status") == "research_started":
        return "continue"

    return "stop"


def build_research_graph():
    """Build the complete multi-agent research graph."""

    workflow = StateGraph(ResearchState)

    # Register all agents.
    workflow.add_node("supervisor", supervisor_agent)
    workflow.add_node("fundamental", fundamental_agent)
    workflow.add_node("technical", technical_agent)
    workflow.add_node("news", news_agent)
    workflow.add_node("risk", risk_agent)
    workflow.add_node("report", report_agent)

    # Starting point.
    workflow.add_edge(START, "supervisor")

    # Validate the research request.
    workflow.add_conditional_edges(
        "supervisor",
        route_after_supervisor,
        {
            "continue": "fundamental",
            "stop": END,
        },
    )

    # Execute the four research agents sequentially.
    workflow.add_edge("fundamental", "technical")
    workflow.add_edge("technical", "news")
    workflow.add_edge("news", "risk")

    # Generate the final report after risk analysis.
    workflow.add_edge("risk", "report")
    workflow.add_edge("report", END)

    return workflow.compile()
