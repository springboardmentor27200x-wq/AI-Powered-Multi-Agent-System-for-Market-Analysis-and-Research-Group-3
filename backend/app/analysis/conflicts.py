"""Cross-agent conflict detection: the single place where 'do the analyses disagree?' is decided.

Used by the risk agent (to write its findings) and by the supervisor (to build the report), so the
two can never drift apart. Pure functions over AgentOutput objects; no I/O.
"""
from __future__ import annotations

from typing import Optional

from app.agents.schemas import AgentOutput, AgentStatus


def _metric(out: Optional[AgentOutput], key: str) -> Optional[float]:
    if out is None or key not in out.metrics:
        return None
    return out.metrics[key].value


def detect_conflicts(technical: Optional[AgentOutput], fundamental: Optional[AgentOutput],
                     news: Optional[AgentOutput]) -> list[dict]:
    """Each conflict: {id, agents, severity, statement}. Agents that failed are ignored."""
    trend = technical.artifacts.get("trend") if technical and technical.status != AgentStatus.FAILED else None
    ni_growth = _metric(fundamental, "net_income_growth_yoy")
    net_margin = _metric(fundamental, "net_margin")
    sentiment = _metric(news, "net_sentiment")
    found: list[dict] = []

    def add(cid, agents, statement):
        found.append({"id": cid, "agents": agents, "severity": "medium", "statement": statement})

    if trend == "upward" and ((ni_growth is not None and ni_growth < 0) or (net_margin is not None and net_margin < 0)):
        add("technical_up_profit_down", ["technical", "fundamental"],
            "Technical indicators are upward, but fundamentals show declining or negative profitability.")
    if trend == "downward" and ni_growth is not None and ni_growth > 0.10 and (net_margin is None or net_margin > 0):
        add("technical_down_profit_up", ["technical", "fundamental"],
            "Technical indicators are downward, while fundamentals show growing profits.")
    if trend == "upward" and sentiment is not None and sentiment < -0.2:
        add("technical_up_news_negative", ["technical", "news"],
            "Technical indicators are upward, but recent news sentiment is predominantly negative.")
    if trend == "downward" and sentiment is not None and sentiment > 0.2:
        add("technical_down_news_positive", ["technical", "news"],
            "Technical indicators are downward, but recent news sentiment is predominantly positive.")
    if news and any("conflicting" in f.statement.lower() for f in news.findings):
        add("news_mixed", ["news"], "News coverage itself contains conflicting positive and negative reports.")
    return found
