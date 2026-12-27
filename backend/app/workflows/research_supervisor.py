from collections.abc import Callable
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.fundamental_agent import (
    generate_fundamental_analysis
)
from app.agents.technical_agent import (
    generate_technical_analysis
)
from app.agents.news_agent import analyze_news
from app.agents.risk_agent import generate_risk_analysis
from app.agents.report_agent import generate_research_report

from app.workflows.research_state import ResearchState


MAX_ATTEMPTS = 2


def run_agent(
    state: ResearchState,
    agent_name: str,
    result_key: str,
    agent_function: Callable[[], dict[str, Any]]
) -> dict[str, Any]:
    """
    Execute an agent, validate its output and record failures.
    """

    errors = dict(state.get("errors", {}))
    retry_counts = dict(state.get("retry_counts", {}))

    retry_counts[agent_name] = (
        retry_counts.get(agent_name, 0) + 1
    )

    try:
        result = agent_function()

        if not isinstance(result, dict):
            raise ValueError("Agent output must be a dictionary.")

        if result.get("status") != "completed":
            raise ValueError("Agent did not return completed status.")

        if result.get("ticker") != state["ticker"]:
            raise ValueError("Agent returned a different ticker.")

        errors.pop(agent_name, None)

        return {
            result_key: result,
            "errors": errors,
            "retry_counts": retry_counts
        }

    except Exception as error:
        errors[agent_name] = str(error)

        return {
            result_key: None,
            "errors": errors,
            "retry_counts": retry_counts
        }


def fundamental_node(state: ResearchState) -> dict:
    return run_agent(
        state,
        "fundamental",
        "fundamental_result",
        lambda: generate_fundamental_analysis(
            state["ticker"]
        )
    )


def technical_node(state: ResearchState) -> dict:
    return run_agent(
        state,
        "technical",
        "technical_result",
        lambda: generate_technical_analysis(
            state["ticker"],
            state["period"]
        )
    )


def news_node(state: ResearchState) -> dict:
    fundamental = state.get("fundamental_result") or {}

    return run_agent(
        state,
        "news",
        "news_result",
        lambda: analyze_news(
            state["ticker"],
            fundamental.get("company_name")
        )
    )


def risk_node(state: ResearchState) -> dict:
    return run_agent(
        state,
        "risk",
        "risk_result",
        lambda: generate_risk_analysis(
            state["ticker"],
            state["period"]
        )
    )


def report_node(state: ResearchState) -> dict:
    report = generate_research_report(state)

    return {
        "report": report,
        "status": report["status"]
    }


def retry_or_continue(agent_name: str, next_node: str):
    """
    Retry a failed agent until the attempt limit is reached.
    """

    def route(state: ResearchState) -> str:
        errors = state.get("errors", {})
        retry_counts = state.get("retry_counts", {})

        if (
            agent_name in errors
            and retry_counts.get(agent_name, 0) < MAX_ATTEMPTS
        ):
            return agent_name

        return next_node

    return route


def build_research_graph():
    graph = StateGraph(ResearchState)

    graph.add_node("fundamental", fundamental_node)
    graph.add_node("technical", technical_node)
    graph.add_node("news", news_node)
    graph.add_node("risk", risk_node)
    graph.add_node("report", report_node)

    graph.add_edge(START, "fundamental")

    graph.add_conditional_edges(
        "fundamental",
        retry_or_continue("fundamental", "technical"),
        ["fundamental", "technical"]
    )

    graph.add_conditional_edges(
        "technical",
        retry_or_continue("technical", "news"),
        ["technical", "news"]
    )

    graph.add_conditional_edges(
        "news",
        retry_or_continue("news", "risk"),
        ["news", "risk"]
    )

    graph.add_conditional_edges(
        "risk",
        retry_or_continue("risk", "report"),
        ["risk", "report"]
    )

    graph.add_edge("report", END)

    return graph.compile()


research_graph = build_research_graph()


def run_research(ticker: str, period: str = "1y") -> dict:
    """
    Run the complete multi-agent research workflow.
    """

    initial_state: ResearchState = {
        "ticker": ticker.strip().upper(),
        "period": period,
        "errors": {},
        "retry_counts": {},
        "status": "running"
    }

    final_state = research_graph.invoke(initial_state)

    return final_state["report"]