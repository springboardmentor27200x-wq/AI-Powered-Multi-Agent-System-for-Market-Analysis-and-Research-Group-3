"""Milestone 4 evaluation: calculation self-test, citation checks, and system-wide aggregation."""
import copy

import mongomock

from app.evaluation.calculations import run_self_test
from app.evaluation.citations import evaluate_citations
from app.evaluation.system import evaluate_system
from app.models import RESEARCH_REPORTS, RESEARCH_TASKS, utcnow
from tests.test_supervisor import build, make_task


# ----------------------------------------------------------------------------- calculation self-test
def test_self_test_passes_every_check_on_the_real_code():
    out = run_self_test()
    assert out["summary"] == {"total": 17, "passed": 17, "failed": 0, "pass_rate": 1.0}
    assert {c["category"] for c in out["checks"]} == {"indicators", "ratios"}
    assert all(c["deviation"] is not None and c["deviation"] <= c["tolerance"] for c in out["checks"])
    assert out["generated_at"] and out["method"]


def test_self_test_is_deterministic_across_runs():
    a, b = run_self_test(), run_self_test()
    assert [c["actual"] for c in a["checks"]] == [c["actual"] for c in b["checks"]]


# ----------------------------------------------------------------------------- citations
def _report():
    sup, db, _, _ = build()
    return sup.run(make_task(db))["report"]


def test_citations_on_a_real_report_are_fully_covered_and_correct():
    out = evaluate_citations(_report())
    assert out["news"] == {"articles_total": 3, "articles_with_source_and_date": 3, "coverage": 1.0}
    assert out["sources"]["completeness"] == 1.0 and out["sources"]["sources_total"] >= 5
    f = out["findings"]
    assert f["citable_findings"] > 0 and f["coverage"] == 0.8     # some findings legitimately cite no single metric
    assert f["correctness"] == 1.0 and f["broken_evidence_links"] == 0 and f["examples_of_problems"] == []


def test_citations_catch_a_number_that_does_not_match_its_cited_metric():
    report = _report()
    section = next(s for s in report["sections"] if s["id"] == "fundamental")
    item = next(i for i in section["items"] if i["kind"] == "calculated" and i["evidence"])
    item["text"] += " (actually 999999.25, not what the metric says)"
    out = evaluate_citations(report)
    assert out["findings"]["correctness"] < 1.0
    assert any("999999.25" in p["problem"] for p in out["findings"]["examples_of_problems"])


def test_citations_ignore_window_labels_and_percent_scaling_not_real_claims():
    report = _report()
    tech = next(s for s in report["sections"] if s["id"] == "technical")
    sma_finding = next(i for i in tech["items"] if "50-day SMA" in i["text"] and i["kind"] == "calculated")
    assert "50" not in evaluate_citations({**report, "sections": [tech]})["findings"]["examples_of_problems"]
    roe_section = next(s for s in report["sections"] if s["id"] == "fundamental")
    roe_metric = next(m for m in roe_section["metrics"] if m["name"] == "roe")
    assert roe_metric["unit"] == "ratio" and roe_metric["value_raw"] is not None
    roe_finding = next(i for i in roe_section["items"] if i["text"].startswith("Return on equity"))
    assert roe_finding["evidence"] == ["roe"]
    out = evaluate_citations(report)
    assert not any("roe" in p["text"].lower() for p in out["findings"]["examples_of_problems"])


def test_citations_flag_a_broken_evidence_link():
    report = _report()
    section = next(s for s in report["sections"] if s["id"] == "risk")
    item = next(i for i in section["items"] if i["kind"] == "calculated" and i["evidence"])
    item["evidence"] = ["a_metric_that_does_not_exist"]
    out = evaluate_citations(report)
    assert out["findings"]["broken_evidence_links"] == 1


def test_citations_on_an_empty_report_do_not_crash():
    out = evaluate_citations({"sections": [], "sources": []})
    assert out["news"]["coverage"] is None and out["findings"]["coverage"] is None


# ----------------------------------------------------------------------------- system aggregation
def make_db_with_tasks(scenarios):
    """Each scenario is a (question, news_kwargs, llm) tuple run through the real Supervisor, so the
    workflow documents and reports are exactly what production code would store."""
    db = mongomock.MongoClient(tz_aware=True)["eval_system_test"]
    for i, (ticker, question) in enumerate(scenarios):
        sup, _, _, _ = build()
        sup.store.db = db   # reuse one shared database across every scenario
        task = {"_id": f"task{i}", "user_id": "u1", "ticker": ticker, "market": "NSE", "requested_period": "1y",
               "status": "data_collected", "created_at": utcnow(), "completed_at": None}
        db[RESEARCH_TASKS].insert_one(task)
        sup.run(task, question)
    return db


def test_system_summary_on_a_fresh_user_has_no_tasks():
    db = mongomock.MongoClient(tz_aware=True)["eval_empty_test"]
    out = evaluate_system(db, "nobody")
    assert out["scope"]["tasks_considered"] == 0
    assert out["agent_completion"]["overall_completion_rate"] is None
    assert out["response_time_ms"] == {"samples": 0, "avg_ms": None, "min_ms": None, "max_ms": None, "p95_ms": None}
    assert out["report_quality"]["reports_evaluated"] == 0
    assert out["workflow_reliability"]["total"] == 0


def test_system_summary_aggregates_completion_timing_and_report_quality():
    db = make_db_with_tasks([("BIG.NS", ""), ("BIG.NS", ""), ("NOPE.NS", "")])  # 2 full successes, 1 with a gap
    out = evaluate_system(db, "u1")
    assert out["scope"]["tasks_considered"] == 3
    ac = out["agent_completion"]
    # NOPE.NS has no market data, so its technical and fundamental analyses are unavailable; news and risk still run.
    assert ac["per_agent"]["technical"] == {"planned": 3, "success": 2, "partial": 0, "failed": 0, "unavailable": 1, "completion_rate": _ratio_(2, 3)}
    assert ac["per_agent"]["fundamental"]["unavailable"] == 1 and ac["per_agent"]["news"]["success"] == 3
    assert ac["per_agent"]["risk"] == {"planned": 3, "success": 2, "partial": 1, "failed": 0, "unavailable": 0, "completion_rate": 1.0}
    assert ac["total_agent_runs"] == 12 and ac["overall_completion_rate"] == _ratio_(10, 12)
    assert out["response_time_ms"]["samples"] == 3 and out["response_time_ms"]["avg_ms"] >= 0
    rq = out["report_quality"]
    assert rq["reports_evaluated"] == 3 and rq["avg_news_citation_coverage"] == 1.0
    wr = out["workflow_reliability"]
    assert wr["completed"] == 2 and wr["completed_with_gaps"] == 1 and wr["failure_rate"] == 0.0


def _ratio_(n, d):
    return round(n / d, 4)


def test_system_summary_scopes_to_the_requesting_user_only():
    db = make_db_with_tasks([("BIG.NS", "")])
    db[RESEARCH_TASKS].update_one({"_id": "task0"}, {"$set": {"user_id": "owner"}})
    assert evaluate_system(db, "owner")["scope"]["tasks_considered"] == 1
    assert evaluate_system(db, "someone_else")["scope"]["tasks_considered"] == 0


def test_system_summary_ignores_tasks_without_a_supervised_workflow():
    db = mongomock.MongoClient(tz_aware=True)["eval_m2_only_test"]
    db[RESEARCH_TASKS].insert_one({"_id": "old", "user_id": "u1", "ticker": "X", "market": "NSE",
                                   "requested_period": "1y", "status": "analyzed", "created_at": utcnow()})
    out = evaluate_system(db, "u1")
    assert out["scope"]["tasks_considered"] == 0


def test_error_recovery_metric_end_to_end():
    db = mongomock.MongoClient(tz_aware=True)["eval_recovery_test"]
    sup, _, _, _ = build(history_failures=2, max_retries=2)
    sup.store.db = db
    task = {"_id": "t", "user_id": "u1", "ticker": "BIG.NS", "market": "NSE", "requested_period": "1y",
           "status": "data_collected", "created_at": utcnow(), "completed_at": None}
    db[RESEARCH_TASKS].insert_one(task)
    sup.run(task)
    out = evaluate_system(db, "u1")
    er = out["error_recovery"]
    assert er["agent_runs_that_needed_a_retry"] == 1 and er["recovered_after_retry"] == 1 and er["recovery_rate"] == 1.0


def test_cost_is_null_without_pricing_and_computed_once_configured():
    db = make_db_with_tasks([("BIG.NS", "")])
    out = evaluate_system(db, "u1")
    assert out["cost"]["pricing_configured"] is False and out["cost"]["estimated_total_usd"] is None
    priced = evaluate_system(db, "u1", input_price_per_mtok=3.0, output_price_per_mtok=15.0)
    assert priced["cost"]["pricing_configured"] is True and priced["cost"]["estimated_total_usd"] == 0.0  # no LLM configured in this scenario


def test_limit_controls_how_many_recent_tasks_are_considered():
    db = make_db_with_tasks([("BIG.NS", ""), ("BIG.NS", ""), ("BIG.NS", "")])
    assert evaluate_system(db, "u1", limit=1)["scope"]["tasks_considered"] == 1
    assert evaluate_system(db, "u1", limit=2)["scope"]["tasks_considered"] == 2
