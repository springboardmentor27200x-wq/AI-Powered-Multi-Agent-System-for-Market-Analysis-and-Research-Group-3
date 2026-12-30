from __future__ import annotations

import logging
from typing import Callable

from app.agents.schemas import AgentOutput, AgentStatus

log = logging.getLogger(__name__)


def guarded(agent_name: str, ticker: str, fn: Callable[[], AgentOutput]) -> AgentOutput:
    """Run an agent body; convert unexpected exceptions into a FAILED output so the
    supervisor (Milestone 3) can decide to retry instead of crashing the workflow."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - deliberate catch-all at the agent boundary
        log.exception("%s agent failed for %s", agent_name, ticker)
        return AgentOutput(agent_name=agent_name, ticker=ticker, status=AgentStatus.FAILED,
                           error=f"{type(exc).__name__}: {exc}", retryable=True)


def failed(agent_name: str, ticker: str, error: str, status: AgentStatus = AgentStatus.FAILED,
           limitations=None, retryable: bool = False) -> AgentOutput:
    return AgentOutput(agent_name=agent_name, ticker=ticker, status=status, error=error,
                       limitations=limitations or [], retryable=retryable)
