
from typing import TypedDict, Any
from langgraph.graph import StateGraph, END

from backend.fundamental_agent import analyze_fundamentals
from backend.technical_agent import analyze_technical_indicators
from backend.news_agent import get_stock_news
from backend.risk_agent import analyze_stock_risk
from backend.recommendation_agent import generate_recommendation


# 1. Shared State
class ResearchState(TypedDict, total=False):

    symbol: str
    ratios: dict
    stock_data: Any

    fundamental_result: dict
    technical_result: dict
    news_result: dict
    risk_result: dict

    recommendation: dict
    errors: list


# 2. Fundamental Node
def fundamental_node(state):

    try:
        result = analyze_fundamentals(state.get("ratios", {}))

        return {"fundamental_result": result}

    except Exception as e:
        return {
            "fundamental_result": {"status": "error"},
            "errors": state.get("errors", []) + [
                f"Fundamental Agent: {str(e)}"
            ]
        }


# 3. Technical Node
def technical_node(state):

    try:
        from backend.technical_indicators import calculate_technical_indicators

        indicators = calculate_technical_indicators(
            state["stock_data"]
        )

        result = analyze_technical_indicators(indicators)

        return {"technical_result": result}

    except Exception as e:
        return {
            "technical_result": {"status": "error"},
            "errors": state.get("errors", []) + [
                f"Technical Agent: {str(e)}"
            ]
        }


# 4. News Node
def news_node(state):

    try:
        result = get_stock_news(state["symbol"])

        if result.get("status") == "error":
            raise ValueError(result.get("message", "News fetching failed"))

        return {"news_result": result}

    except Exception as e:
        return {
            "news_result": {"status": "error"},
            "errors": state.get("errors", []) + [
                f"News Agent: {str(e)}"
            ]
        }


# 5. Risk Node
def risk_node(state):

    try:
        result = analyze_stock_risk(state["stock_data"])

        return {"risk_result": result}

    except Exception as e:
        return {
            "risk_result": {"status": "error"},
            "errors": state.get("errors", []) + [
                f"Risk Agent: {str(e)}"
            ]
        }


# 6. Recommendation Node
def recommendation_node(state):

    result = generate_recommendation(
        technical=state.get("technical_result", {}),
        fundamental=state.get("fundamental_result", {}),
        risk=state.get("risk_result", {}),
        news=state.get("news_result", {})
    )

    return {"recommendation": result}


# 7. Create Supervisor Workflow
def create_research_workflow():

    workflow = StateGraph(ResearchState)

    workflow.add_node("fundamental", fundamental_node)
    workflow.add_node("technical", technical_node)
    workflow.add_node("news", news_node)
    workflow.add_node("risk", risk_node)
    workflow.add_node("recommendation", recommendation_node)

    workflow.set_entry_point("fundamental")

    workflow.add_edge("fundamental", "technical")
    workflow.add_edge("technical", "news")
    workflow.add_edge("news", "risk")
    workflow.add_edge("risk", "recommendation")
    workflow.add_edge("recommendation", END)

    return workflow.compile()

