"""Summarize persisted research workflow metrics for a repeatable evaluation sample."""
from __future__ import annotations

import argparse
import json
from math import ceil

from sqlalchemy.orm import joinedload

from app.db.database import SessionLocal
from app.db.models import ResearchTask


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, ceil(percentile * len(ordered)) - 1)]


def collect_metrics(limit: int = 100) -> dict:
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")

    with SessionLocal() as db:
        tasks = (db.query(ResearchTask)
                 .options(joinedload(ResearchTask.research_report))
                 .order_by(ResearchTask.created_at.desc(), ResearchTask.id.desc())
                 .limit(limit).all())

    completed = [task for task in tasks if task.status == "completed"]
    failed = [task for task in tasks if task.status == "failed"]
    durations = []
    article_total = 0
    article_attributed = 0
    partial_reports = 0
    claim_total = 0
    claim_cited = 0
    for task in completed:
        report = task.research_report.report_json if task.research_report else None
        if not isinstance(report, dict):
            continue
        duration = (report.get("performance") or {}).get("workflow_duration_ms")
        if isinstance(duration, (int, float)) and duration >= 0:
            durations.append(float(duration))
        if report.get("overall_status") == "partial":
            partial_reports += 1
        sources_by_id = {
            source.get("id"): source
            for source in report.get("sources", [])
            if isinstance(source, dict) and source.get("id") and source.get("url")
        }
        claims = report.get("citation_claims") or []
        claim_total += len(claims)
        claim_cited += sum(
            bool(claim.get("source_ids")) and all(source_id in sources_by_id for source_id in claim["source_ids"])
            for claim in claims if isinstance(claim, dict)
        )
        articles = (report.get("news") or {}).get("articles") or []
        article_total += len(articles)
        article_attributed += sum(
            bool(item.get("source") and item.get("url") and item.get("published_at"))
            for item in articles if isinstance(item, dict)
        )

    return {
        "sample_size": len(tasks),
        "task_status_counts": {
            "completed": len(completed),
            "completed_with_partial_report": partial_reports,
            "failed": len(failed),
            "other_or_in_progress": len(tasks) - len(completed) - len(failed),
        },
        "completion_rate": round(len(completed) / len(tasks), 4) if tasks else None,
        "workflow_duration_ms": {
            "sample_size": len(durations),
            "median": _percentile(durations, 0.5),
            "p95": _percentile(durations, 0.95),
        },
        "news_article_attribution": {
            "articles": article_total,
            "with_source_url_and_publication_date": article_attributed,
            "metadata_coverage": round(article_attributed / article_total, 4) if article_total else None,
            "note": "Metadata coverage is not a factual citation correctness score.",
        },
        "report_claim_citation_coverage": {
            "claims": claim_total,
            "claims_with_resolvable_source_links": claim_cited,
            "coverage": round(claim_cited / claim_total, 4) if claim_total else None,
            "note": "Resolvable links do not prove that a source supports its claim; review citation correctness manually.",
        },
        "cost_per_task": {
            "value": None,
            "note": "Use metered provider billing for this sample; the app does not receive reliable cost data from its providers.",
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=100, help="Most recent tasks to include (1-1000)")
    args = parser.parse_args()
    print(json.dumps(collect_metrics(args.limit), indent=2))


if __name__ == "__main__":
    main()
