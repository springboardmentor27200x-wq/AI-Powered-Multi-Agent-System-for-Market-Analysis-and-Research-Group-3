
from typing import Annotated, Any, TypedDict
import operator


class ResearchState(TypedDict, total=False):
    # Research request information
    symbol: str
    start: str
    end: str
    interval: str

    # Individual agent results
    fundamental_result: dict[str, Any]
    technical_result: dict[str, Any]
    news_result: dict[str, Any]
    risk_result: dict[str, Any]

    # Accumulated agent tracking
    completed_agents: Annotated[list[str], operator.add]
    failed_agents: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]

    # Final report and workflow status
    final_report: dict[str, Any]
    status: str
