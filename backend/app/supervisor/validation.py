"""Structural checks on an agent's output before the supervisor trusts it.

An 'error' issue means the output is not usable as delivered (the supervisor retries, and if it is
still bad the agent is downgraded to partial). A 'warning' is recorded but does not trigger a retry."""
from __future__ import annotations

import math
from typing import Optional

from app.agents.schemas import AgentOutput, AgentStatus

REQUIRED_METRICS = {   # for success/partial outputs: at least one of these must carry a value
    "technical": ["last_close"],
    "fundamental": ["revenue", "net_income"],
    "news": ["article_count"],
    "risk": ["hist_vol_annualized", "max_drawdown"],
}


def _issue(severity: str, message: str) -> dict:
    return {"severity": severity, "message": message}


def validate_output(name: str, out: Optional[AgentOutput]) -> list[dict]:
    if out is None:
        return [_issue("error", "The agent returned no output.")]
    issues: list[dict] = []
    if out.agent_name != name:
        issues.append(_issue("error", f"Output is labelled '{out.agent_name}' but came from the {name} agent."))
    if not out.ticker:
        issues.append(_issue("error", "Output has no ticker."))
    for key, m in out.metrics.items():
        if m.value is not None and not math.isfinite(m.value):
            issues.append(_issue("error", f"Metric '{key}' is not a finite number."))

    if out.status in (AgentStatus.FAILED, AgentStatus.UNAVAILABLE):
        if not out.error:
            issues.append(_issue("warning", "The agent reported a failure without saying why."))
        return issues

    if out.status == AgentStatus.SUCCESS and out.error:
        issues.append(_issue("error", "A successful output should not carry an error message."))
    needed = REQUIRED_METRICS.get(name, [])
    if needed and not any(out.metrics.get(k) is not None and out.metrics[k].value is not None for k in needed):
        # Risk without prices is legitimately partial; everything else must carry its core numbers.
        if not (name == "risk" and out.status == AgentStatus.PARTIAL):
            issues.append(_issue("error", f"None of the core metrics ({', '.join(needed)}) has a value."))
    if name == "technical" and out.status != AgentStatus.FAILED and "chart_data" not in out.artifacts:
        issues.append(_issue("error", "Technical output has no chart data."))
    if name == "fundamental" and not out.artifacts.get("history"):
        issues.append(_issue("error", "Fundamental output has no yearly history."))
    for s in out.sources:
        if s.retrieved_at is None:
            issues.append(_issue("error", f"Source '{s.title}' has no retrieval time."))
        if s.source_type == "news" and (not s.url or s.published_at is None):
            issues.append(_issue("error", f"News source '{s.title}' is missing its link or publication date."))
    if name == "news" and out.status == AgentStatus.SUCCESS:
        for it in out.artifacts.get("items", []):
            if not it.get("url") or not it.get("published_at") or not it.get("sentiment"):
                issues.append(_issue("error", "A news item is missing its link, date or sentiment."))
                break
    return issues


def has_errors(issues: list[dict]) -> bool:
    return any(i["severity"] == "error" for i in issues)
