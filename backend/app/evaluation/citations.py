"""Citation coverage and correctness for a consolidated report (see supervisor/report.py).

Two separate, narrowly-defined checks, kept apart rather than blended into one score:

1. News citation coverage: of the articles a report cites, how many carry a real link and date?
   This is the brief's "News summaries include source links and dates" / "citation coverage" criteria
   in their most literal sense.
2. Finding-evidence coverage and correctness: a "calculated" finding may name the metrics it comes from
   (`Finding.evidence`, see app/agents/schemas.py). Coverage is whether that link exists; correctness is
   whether the numbers written in the finding's own sentence actually match the metric values it cites,
   reusing the same number-matching the Milestone 3 LLM-text guard uses (app/supervisor/guard.py).

Not every "calculated" finding declares evidence today (some, such as a news event count, are not tied
to one specific metric key) - see Known Limitations in MILESTONE4.md. Coverage reports this honestly
rather than crediting a finding that cites nothing.
"""
from __future__ import annotations

import re

from app.supervisor.guard import unsupported_numbers

# "50-day SMA", "200-day moving average": the number names which indicator, it is not a cited value.
_WINDOW_LABEL = re.compile(r"\b\d+-(?:day|period|year)\b", re.IGNORECASE)
# A confidence level named in the method, e.g. "5% of historical days", "95% historical VaR": the
# parameter the metric is called by, not a value it reports.
_CONFIDENCE_LABEL = re.compile(r"\b\d+%\s+of\b|\b\d+%\s+(?:historical\s+)?VaR\b", re.IGNORECASE)

CITABLE_KINDS = ("fact", "calculated")


def _ratio(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def news_citation_coverage(report: dict) -> dict:
    articles = next((s["articles"] for s in report.get("sections", []) if s["id"] == "news"), [])
    cited = [a for a in articles if a.get("url") and a.get("published_at")]
    return {"articles_total": len(articles), "articles_with_source_and_date": len(cited),
           "coverage": _ratio(len(cited), len(articles))}


def source_completeness(report: dict) -> dict:
    """Every source in the report should say when it was retrieved; news sources should also have a link and date."""
    sources = report.get("sources", [])
    with_retrieval = [s for s in sources if s.get("retrieved_at")]
    news = [s for s in sources if s.get("type") == "news"]
    news_ok = [s for s in news if s.get("url") and s.get("published_at")]
    return {"sources_total": len(sources), "sources_with_retrieval_time": len(with_retrieval),
           "completeness": _ratio(len(with_retrieval), len(sources)),
           "news_sources_total": len(news), "news_sources_with_link_and_date": len(news_ok)}


def finding_evidence(report: dict) -> dict:
    """Coverage: does a calculated finding name the metric(s) it is calculated from?
    Correctness: of those, do the numbers in its sentence match that metric's actual value?
    """
    citable = covered = checked = consistent = broken_links = 0
    examples: list[dict] = []
    for section in report.get("sections", []):
        if not section.get("planned"):
            continue
        metrics = {m["name"]: m for m in section.get("metrics", [])}
        for item in section.get("items", []):
            if item.get("kind") != "calculated":
                continue
            citable += 1
            evidence = item.get("evidence") or []
            if not evidence:
                continue
            covered += 1
            known = [e for e in evidence if e in metrics]
            if len(known) != len(evidence):
                broken_links += 1
                examples.append({"section": section["id"], "text": item["text"], "problem": "evidence names a metric not in this report"})
                continue
            raw = []
            for e in known:
                v = metrics[e].get("value_raw")
                if v is None:
                    continue
                raw.append(v)
                if metrics[e].get("unit") == "ratio":   # e.g. 0.127 is written in the finding as "12.7%"
                    raw.append(v * 100)
            if not raw:
                continue  # the metric exists but has no numeric value to check the wording against
            text = _WINDOW_LABEL.sub("", item["text"])  # drop "50-day", "200-day" etc: names, not cited values
            text = _CONFIDENCE_LABEL.sub("", text)        # drop "5% of...", "95% VaR": the method's name, not its value
            if not re.search(r"\d", text):
                continue  # nothing left to check: the finding only names the indicators, cites no number
            checked += 1
            facts = " ".join(str(v) for v in raw)
            bad_numbers = unsupported_numbers(text, facts)
            if bad_numbers:
                examples.append({"section": section["id"], "text": item["text"],
                                 "problem": f"numbers not matching the cited metric: {bad_numbers}"})
            else:
                consistent += 1
    return {"citable_findings": citable, "findings_with_evidence": covered, "coverage": _ratio(covered, citable),
           "findings_checked_for_consistency": checked, "findings_numerically_consistent": consistent,
           "correctness": _ratio(consistent, checked), "broken_evidence_links": broken_links,
           "examples_of_problems": examples[:5]}


def evaluate_citations(report: dict) -> dict:
    return {"news": news_citation_coverage(report), "sources": source_completeness(report),
           "findings": finding_evidence(report)}
