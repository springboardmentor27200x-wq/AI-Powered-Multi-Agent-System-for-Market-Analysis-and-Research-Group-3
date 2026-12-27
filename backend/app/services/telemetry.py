"""In-memory operational & evaluation telemetry tracker for admin metrics."""

from collections import deque
from datetime import datetime, timezone
from threading import Lock
from typing import Any, Deque, Dict, List

_RUN_HISTORY: Deque[Dict[str, Any]] = deque(maxlen=100)
_LOCK = Lock()

# Estimated Flash-Lite pricing ($ per 1M tokens) for operational cost reporting
_INPUT_COST_PER_1M = 0.075
_OUTPUT_COST_PER_1M = 0.30


def estimate_cost_usd(input_tokens: int, output_tokens: int) -> float:
    cost = ((input_tokens / 1_000_000) * _INPUT_COST_PER_1M) + (
        (output_tokens / 1_000_000) * _OUTPUT_COST_PER_1M
    )
    return round(cost, 6)


def compute_report_completeness(report_markdown: str) -> Dict[str, Any]:
    """Checks presence of core sections required by the StockSage specification."""
    required = [
        ("Advisory Verdict", ("advisory verdict", "executive summary")),
        ("Factual Baseline vs AI", ("factual baseline", "ai interpretation", "valuation")),
        ("Conflicts & Watchpoints", ("conflicts", "watchpoints", "risk")),
        ("Sources & Citations", ("supporting sources", "catalysts", "http")),
        ("Data Limitations", ("limitations", "disclaimer")),
    ]
    lower = (report_markdown or "").lower()
    matched = [label for label, aliases in required if any(a in lower for a in aliases)]
    score_pct = round((len(matched) / len(required)) * 100.0, 1)
    return {
        "score_pct": score_pct,
        "matched_sections": matched,
        "total_required": len(required),
    }


def record_workflow_run(
    symbol: str,
    period: str,
    total_ms: int,
    agent_outputs: Dict[str, Dict[str, Any]],
    report: Dict[str, Any],
    retries: Dict[str, int],
    source_count: int,
    token_usage: Dict[str, int],
) -> None:
    in_tok = int(token_usage.get("input_tokens") or 0)
    out_tok = int(token_usage.get("output_tokens") or 0) + int(token_usage.get("thought_tokens") or 0)
    completeness = compute_report_completeness(report.get("report_markdown") or "")
    agent_statuses = {
        name: (agent_outputs.get(name) or {}).get("status", "failed")
        for name in ("fundamental", "technical", "news", "risk")
    }
    completed_agents = sum(1 for st in agent_statuses.values() if st in ("success", "fallback", "unavailable"))
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "symbol": symbol,
        "period": period,
        "total_execution_ms": int(total_ms),
        "agent_statuses": agent_statuses,
        "agent_completion_rate_pct": round((completed_agents / 4) * 100.0, 1),
        "report_status": report.get("status", "unknown"),
        "recommendation": report.get("recommendation"),
        "retries_triggered": sum(int(v or 0) for v in (retries or {}).values()),
        "source_count": int(source_count),
        "report_completeness_pct": completeness["score_pct"],
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "total_tokens": int(token_usage.get("total_tokens") or (in_tok + out_tok)),
        "estimated_cost_usd": estimate_cost_usd(in_tok, out_tok),
    }
    with _LOCK:
        _RUN_HISTORY.appendleft(entry)


def get_telemetry_summary() -> Dict[str, Any]:
    with _LOCK:
        runs: List[Dict[str, Any]] = list(_RUN_HISTORY)

    if not runs:
        return {
            "total_runs": 0,
            "avg_response_time_ms": 0,
            "avg_completion_rate_pct": 0.0,
            "avg_report_completeness_pct": 0.0,
            "avg_source_count": 0.0,
            "avg_cost_usd": 0.0,
            "total_retries": 0,
            "agent_status_breakdown": {},
            "recent_runs": [],
        }

    n = len(runs)
    breakdown: Dict[str, Dict[str, int]] = {}
    for run in runs:
        for agent, st in run["agent_statuses"].items():
            counts = breakdown.setdefault(agent, {})
            counts[st] = counts.get(st, 0) + 1

    return {
        "total_runs": n,
        "avg_response_time_ms": round(sum(r["total_execution_ms"] for r in runs) / n),
        "avg_completion_rate_pct": round(sum(r["agent_completion_rate_pct"] for r in runs) / n, 1),
        "avg_report_completeness_pct": round(sum(r["report_completeness_pct"] for r in runs) / n, 1),
        "avg_source_count": round(sum(r["source_count"] for r in runs) / n, 1),
        "avg_cost_usd": round(sum(r["estimated_cost_usd"] for r in runs) / n, 6),
        "total_retries": sum(r["retries_triggered"] for r in runs),
        "agent_status_breakdown": breakdown,
        "recent_runs": runs[:20],
    }
