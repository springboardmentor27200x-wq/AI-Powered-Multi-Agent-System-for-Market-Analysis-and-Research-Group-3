"""Aggregates the operational metrics named in the project brief - agent completion rate, error
recovery, response time, operational cost, report completeness and citation quality - across one
user's own research tasks. Scoped to tasks run through the Milestone 3 supervised workflow, since that
is what records per-agent timing, retry counts and (if an LLM is configured) token usage; a task run
only through the Milestone 2 per-agent endpoints has no `workflow` document to read.
"""
from __future__ import annotations

from typing import Optional

from app.evaluation.citations import evaluate_citations
from app.models import RESEARCH_REPORTS, RESEARCH_TASKS
from app.supervisor.state import AGENT_ORDER

_OK = ("success", "partial")
_TERMINAL = ("completed", "completed_with_gaps", "failed")


def _ratio(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


def _percentile(sorted_values: list[float], pct: float) -> Optional[float]:
    if not sorted_values:
        return None
    idx = min(len(sorted_values) - 1, max(0, round(pct / 100 * (len(sorted_values) - 1))))
    return sorted_values[idx]


def _agent_completion(workflows: list[dict]) -> dict:
    per_agent = {a: {"planned": 0, "success": 0, "partial": 0, "failed": 0, "unavailable": 0} for a in AGENT_ORDER}
    for w in workflows:
        for name, info in (w.get("agents") or {}).items():
            if name not in per_agent or info.get("state") == "skipped":
                continue
            per_agent[name]["planned"] += 1
            status = info.get("status")
            if status in per_agent[name]:
                per_agent[name][status] += 1
    total_planned = sum(a["planned"] for a in per_agent.values())
    total_ok = sum(a["success"] + a["partial"] for a in per_agent.values())
    for a in per_agent.values():
        a["completion_rate"] = _ratio(a["success"] + a["partial"], a["planned"])
    return {"per_agent": per_agent, "overall_completion_rate": _ratio(total_ok, total_planned),
           "total_agent_runs": total_planned}


def _error_recovery(workflows: list[dict]) -> dict:
    retried = recovered = 0
    for w in workflows:
        for info in (w.get("agents") or {}).values():
            if (info.get("attempts") or 0) > 1:
                retried += 1
                if info.get("status") in _OK:
                    recovered += 1
    return {"agent_runs_that_needed_a_retry": retried, "recovered_after_retry": recovered,
           "recovery_rate": _ratio(recovered, retried)}


def _response_time(workflows: list[dict]) -> dict:
    samples = sorted(w["duration_ms"] for w in workflows if w.get("state") in _TERMINAL and w.get("duration_ms") is not None)
    if not samples:
        return {"samples": 0, "avg_ms": None, "min_ms": None, "max_ms": None, "p95_ms": None}
    return {"samples": len(samples), "avg_ms": round(sum(samples) / len(samples)), "min_ms": samples[0],
           "max_ms": samples[-1], "p95_ms": _percentile(samples, 95)}


def _cost(workflows: list[dict], input_price_per_mtok: float, output_price_per_mtok: float) -> dict:
    total_in = sum((w.get("llm") or {}).get("input_tokens", 0) for w in workflows)
    total_out = sum((w.get("llm") or {}).get("output_tokens", 0) for w in workflows)
    with_llm = sum(1 for w in workflows if (w.get("llm") or {}).get("calls", 0) > 0)
    priced = input_price_per_mtok > 0 or output_price_per_mtok > 0
    total_usd = (total_in / 1_000_000 * input_price_per_mtok + total_out / 1_000_000 * output_price_per_mtok) if priced else None
    return {"pricing_configured": priced, "total_input_tokens": total_in, "total_output_tokens": total_out,
           "tasks_with_llm_calls": with_llm, "estimated_total_usd": round(total_usd, 4) if total_usd is not None else None,
           "estimated_usd_per_task": round(total_usd / len(workflows), 6) if (total_usd is not None and workflows) else None,
           "note": None if priced else "Set ANTHROPIC_INPUT_COST_PER_MTOK / ANTHROPIC_OUTPUT_COST_PER_MTOK to estimate cost; "
                                       "left unset, cost is reported as unknown rather than guessed."}


def _report_quality(reports: list[dict]) -> dict:
    if not reports:
        return {"reports_evaluated": 0, "avg_completeness_score": None, "avg_news_citation_coverage": None,
               "avg_finding_evidence_coverage": None, "avg_finding_evidence_correctness": None}
    completeness, news_cov, find_cov, find_correct = [], [], [], []
    for r in reports:
        completeness.append(r.get("completeness", {}).get("score"))
        c = evaluate_citations(r)
        if c["news"]["coverage"] is not None:
            news_cov.append(c["news"]["coverage"])
        if c["findings"]["coverage"] is not None:
            find_cov.append(c["findings"]["coverage"])
        if c["findings"]["correctness"] is not None:
            find_correct.append(c["findings"]["correctness"])
    avg = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
    return {"reports_evaluated": len(reports), "avg_completeness_score": avg([x for x in completeness if x is not None]),
           "avg_news_citation_coverage": avg(news_cov), "avg_finding_evidence_coverage": avg(find_cov),
           "avg_finding_evidence_correctness": avg(find_correct)}


def _workflow_reliability(workflows: list[dict]) -> dict:
    counts = {s: sum(1 for w in workflows if w.get("state") == s) for s in _TERMINAL}
    total = sum(counts.values())
    return {**counts, "total": total, "failure_rate": _ratio(counts["failed"], total)}


def evaluate_system(db, user_id, limit: int = 50, input_price_per_mtok: float = 0.0,
                    output_price_per_mtok: float = 0.0) -> dict:
    tasks = list(db[RESEARCH_TASKS].find({"user_id": user_id, "workflow": {"$exists": True}})
                .sort("created_at", -1).limit(limit))
    workflows = [t["workflow"] for t in tasks]
    reports = [doc["report_json"] for doc in db[RESEARCH_REPORTS].find({"task_id": {"$in": [t["_id"] for t in tasks]}})]

    return {
        "scope": {"tasks_considered": len(tasks), "window": f"most recent {limit} tasks",
                 "note": "Only tasks run through the supervised research workflow are included; "
                         "tasks run only through the per-agent (Milestone 2) endpoints have no workflow record."},
        "agent_completion": _agent_completion(workflows),
        "error_recovery": _error_recovery(workflows),
        "response_time_ms": _response_time(workflows),
        "cost": _cost(workflows, input_price_per_mtok, output_price_per_mtok),
        "report_quality": _report_quality(reports),
        "workflow_reliability": _workflow_reliability(workflows),
    }
