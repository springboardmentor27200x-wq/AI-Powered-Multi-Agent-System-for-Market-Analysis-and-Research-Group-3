"""Shared state of one research workflow (what the LangGraph nodes read and update)."""
from __future__ import annotations

from datetime import datetime
from typing import Optional, TypedDict

from app.agents.schemas import AgentOutput

AGENT_ORDER = ("technical", "fundamental", "news", "risk")


class ResearchState(TypedDict, total=False):
    task: dict                         # the research_tasks document
    question: str                      # optional user focus, e.g. "is it risky?"
    peers: tuple[str, ...]
    plan: list[str]                    # agents to run, in order (risk always last)
    plan_source: str                   # "default" | "keywords" | "llm"
    plan_reason: str
    cursor: int                        # index into plan of the agent being handled
    current: Optional[str]             # agent being handled now, None when the plan is finished
    retry: bool                        # set by validation: run the same agent again
    agents: dict[str, dict]            # per-agent progress for the UI
    attempts: dict[str, int]
    results: dict[str, AgentOutput]
    validation: dict[str, list[dict]]  # agent -> issues found in its output
    conflicts: list[dict]
    report: Optional[dict]
    events: list[dict]                 # supervisor activity log
    llm_usage: dict                    # {"calls": n, "input_tokens": n, "output_tokens": n, "used_for": [...]}
    status: str                        # running | completed | completed_with_gaps | failed
    started_at: datetime
    finished_at: Optional[datetime]
