from app.evaluate import audit, benchmark, run_task
from app.schemas.reports import ReportContent


def test_evaluation_runs_research_with_recovery(auth_client, seeded, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    monkeypatch.setattr(app_settings, "research_max_attempts", 3)
    result = benchmark(auth_client)
    assert result["passed"], result
    assert result["tasks_completed"] == result["tasks_total"] == 4
    assert result["news_retry_recovered"]
    assert result["mean_ms"] > 0
    assert sum(r["facts_correct"] for r in result["runs"]) == 4
    assert sum(r["calculations_total"] for r in result["runs"]) == 44
    assert [r["usable_sections"] for r in result["runs"]] == [4, 4, 2, 2]


def test_evaluation_rejects_wrong_and_missing_evidence(
    auth_client, seeded, app_settings, monkeypatch
):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    run_task(auth_client, "AAPL")
    report_id = auth_client.get("/api/reports").json()["items"][0]["report_id"]
    report = ReportContent.model_validate(
        auth_client.get(f"/api/reports/{report_id}").json()["content"]
    )
    facts = {row.section: row for row in report.evidence.values() if row.kind == "fact"}
    news, income = facts["news"], facts["fundamental"]
    news.source_ids = income.source_ids.copy()
    income.text = "Annual net income doubled."
    report.metrics.risk.maximum_drawdown = 99
    report.interpretations[0].evidence_ids = [9999]
    result = audit("AAPL", report)
    # Both source IDs resolve but neither source supports its claim.
    assert result["evidence_covered"] == result["evidence_total"]
    assert result["facts_correct"] == 0
    assert result["calculation_errors"] == ["maximum_drawdown"]
    assert result["interpretations_covered"] == result["interpretations_total"] - 1

    income.source_ids = [9999]
    report.quality.pop("risk")
    result = audit("AAPL", report)
    assert result["evidence_covered"] == result["evidence_total"] - 1
    assert not result["complete"]
