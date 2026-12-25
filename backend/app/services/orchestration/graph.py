"""Compiled LangGraph StateGraph topology for EquityLens multi-agent supervisor workflow."""

from langgraph.graph import END, START, StateGraph

from backend.app.services.orchestration.nodes import (
    capture_shared_snapshot_node,
    conflict_detection_node,
    fail_workflow_node,
    fundamental_node,
    initialize_workflow_node,
    news_sentiment_node,
    persist_report_node,
    prepare_data_node,
    risk_analysis_node,
    specialist_join_node,
    supervisor_synthesis_node,
    technical_node,
    validate_report_node,
    validate_request_node,
)
from backend.app.services.orchestration.state import WorkflowState


def _route_after_validate_request(state: WorkflowState) -> str:
    if state.get("route_reason") == "INVALID_REQUEST":
        return "fail_workflow"
    return "prepare_data"


def _route_after_capture_snapshot(state: WorkflowState):
    if state.get("route_reason") == "INSUFFICIENT_ALL_DATA":
        return "conflict_detection"
    # Parallel LangGraph fan-out to independent specialist branches
    return ["fundamental_node", "technical_node", "news_sentiment_node"]


def _route_after_specialist_join(state: WorkflowState) -> str:
    if state.get("route_reason") == "ALL_UPSTREAM_FAILED":
        return "fail_workflow"
    return "risk_analysis"


def _route_after_validate_report(state: WorkflowState) -> str:
    reason = state.get("route_reason")
    if reason == "REPAIR_DETERMINISTIC":
        return "supervisor_synthesis"
    if reason == "REPORT_INVALID":
        return "fail_workflow"
    return "persist_report"


def build_research_workflow_graph():
    builder = StateGraph(WorkflowState)

    builder.add_node("initialize_workflow", initialize_workflow_node)
    builder.add_node("validate_request", validate_request_node)
    builder.add_node("prepare_data", prepare_data_node)
    builder.add_node("capture_shared_snapshot", capture_shared_snapshot_node)

    builder.add_node("fundamental_node", fundamental_node)
    builder.add_node("technical_node", technical_node)
    builder.add_node("news_sentiment_node", news_sentiment_node)
    builder.add_node("specialist_join", specialist_join_node)

    builder.add_node("risk_analysis", risk_analysis_node)
    builder.add_node("conflict_detection", conflict_detection_node)
    builder.add_node("supervisor_synthesis", supervisor_synthesis_node)
    builder.add_node("validate_report", validate_report_node)
    builder.add_node("persist_report", persist_report_node)
    builder.add_node("fail_workflow", fail_workflow_node)

    builder.add_edge(START, "initialize_workflow")
    builder.add_edge("initialize_workflow", "validate_request")
    builder.add_conditional_edges(
        "validate_request",
        _route_after_validate_request,
        {"fail_workflow": "fail_workflow", "prepare_data": "prepare_data"},
    )
    builder.add_edge("prepare_data", "capture_shared_snapshot")
    builder.add_conditional_edges(
        "capture_shared_snapshot",
        _route_after_capture_snapshot,
        {
            "conflict_detection": "conflict_detection",
            "fundamental_node": "fundamental_node",
            "technical_node": "technical_node",
            "news_sentiment_node": "news_sentiment_node",
        },
    )

    # Synchronized fan-in barrier: specialist_join runs ONLY once all three parallel nodes finish
    builder.add_edge(["fundamental_node", "technical_node", "news_sentiment_node"], "specialist_join")

    builder.add_conditional_edges(
        "specialist_join",
        _route_after_specialist_join,
        {"fail_workflow": "fail_workflow", "risk_analysis": "risk_analysis"},
    )
    builder.add_edge("risk_analysis", "conflict_detection")
    builder.add_edge("conflict_detection", "supervisor_synthesis")
    builder.add_edge("supervisor_synthesis", "validate_report")
    builder.add_conditional_edges(
        "validate_report",
        _route_after_validate_report,
        {
            "supervisor_synthesis": "supervisor_synthesis",
            "fail_workflow": "fail_workflow",
            "persist_report": "persist_report",
        },
    )
    builder.add_edge("persist_report", END)
    builder.add_edge("fail_workflow", END)

    return builder.compile()


COMPILED_RESEARCH_GRAPH = build_research_workflow_graph()
