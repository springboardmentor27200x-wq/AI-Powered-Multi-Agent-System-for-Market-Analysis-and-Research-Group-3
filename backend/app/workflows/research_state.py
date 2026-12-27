from typing import Any, TypedDict


class ResearchState(TypedDict, total=False):
    """
    Shared state passed between the LangGraph research agents.
    """

    ticker: str
    period: str

    fundamental_result: dict[str, Any] | None
    technical_result: dict[str, Any] | None
    news_result: dict[str, Any] | None
    risk_result: dict[str, Any] | None

    errors: dict[str, str]
    retry_counts: dict[str, int]

    report: dict[str, Any] | None
    status: str