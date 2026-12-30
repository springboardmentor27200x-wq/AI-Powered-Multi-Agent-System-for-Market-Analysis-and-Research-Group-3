"""Turns the user's request into the list of agents to run.

Order of preference: LLM (if configured and the user asked something) -> keyword rules -> full plan.
Whatever produces the plan, `sanitize_plan` guarantees it is valid: only known agents, no repeats, at
least one analysis agent, and the risk agent always last (it cross-checks the others)."""
from __future__ import annotations

import json
import re
from typing import Optional

from app.llm import LLMClient, LLMError, LLMResult
from app.supervisor.state import AGENT_ORDER

KEYWORDS = {
    "technical": ["technical", "chart", "trend", "momentum", "rsi", "macd", "moving average", "indicator", "price action"],
    "fundamental": ["fundamental", "valuation", "earnings", "profit", "revenue", "debt", "financial", "p/e", "balance sheet", "margin"],
    "news": ["news", "sentiment", "headline", "announcement", "press", "media"],
    "risk": ["risk", "volatil", "drawdown", "downside", "safe"],
}
ANALYSIS_AGENTS = ("technical", "fundamental", "news")

PLANNER_SYSTEM = (
    "You plan stock research. Choose which analysis agents to run for the user's question. Agents: "
    "technical (price trend, indicators), fundamental (financial statements, ratios, valuation), "
    "news (recent articles and sentiment), risk (volatility, drawdown, conflicts). "
    "Reply with JSON only: {\"agents\": [\"...\"], \"reason\": \"one short sentence\"}. "
    "When the question is broad or unclear, choose all of them."
)


def sanitize_plan(names) -> list[str]:
    seen: list[str] = []
    for n in names or []:
        n = str(n).strip().lower()
        if n in AGENT_ORDER and n not in seen:
            seen.append(n)
    if not any(a in seen for a in ANALYSIS_AGENTS):
        return list(AGENT_ORDER)
    ordered = [a for a in AGENT_ORDER if a in seen and a != "risk"]
    return ordered + ["risk"]  # risk always runs, and last


def keyword_plan(question: str) -> Optional[list[str]]:
    q = question.lower()
    hits = [a for a, words in KEYWORDS.items() if any(w in q for w in words)]
    return sanitize_plan(hits) if hits else None


def _parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError("no JSON object in the reply")
    return json.loads(match.group(0))


def make_plan(question: str, llm: Optional[LLMClient], usage: Optional[dict] = None) -> tuple[list[str], str, str]:
    """Returns (plan, source, reason). Never raises."""
    question = (question or "").strip()
    if not question:
        return list(AGENT_ORDER), "default", "No specific question, so all four agents run."

    note = ""
    if llm is not None:
        try:
            res: LLMResult = llm.complete(PLANNER_SYSTEM, f"Question: {question}", max_tokens=200)
            if usage is not None:
                usage["calls"] += 1
                usage["input_tokens"] += res.input_tokens
                usage["output_tokens"] += res.output_tokens
                usage["used_for"].append("planning")
            data = _parse_json(res.text)
            plan = sanitize_plan(data.get("agents"))
            reason = str(data.get("reason") or "Chosen by the planning model.")[:200]
            return plan, "llm", reason
        except (LLMError, ValueError, TypeError, json.JSONDecodeError) as exc:
            note = f" (LLM planning unavailable: {type(exc).__name__}; used keyword rules)"

    plan = keyword_plan(question)
    if plan:
        return plan, "keywords", f"Question mentions {', '.join(a for a in plan if a != 'risk') or 'risk'}.{note}"
    return list(AGENT_ORDER), "default", f"Question not specific enough to narrow the plan, so all four agents run.{note}"
