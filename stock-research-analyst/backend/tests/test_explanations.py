from app.analysis.explanations import add_explanations


def _report(text="RSI is 72.0.", evidence=("rsi_14",)):
    return {"sections": [{"id": "technical", "planned": True,
                          "metrics": [{"name": "rsi_14", "label": "RSI (14)", "value": "72.0", "value_raw": 72.0, "unit": "index"}],
                          "items": [{"text": text, "kind": "calculated", "evidence": list(evidence)}]}],
            "sources": [{"type": "market_data", "title": "Prices"}, {"type": "news", "title": "Article"}]}


def _why(report):
    return add_explanations(report)["sections"][0]["items"][0]["explanation"]


def test_matching_finding_shows_metric_formula_and_section_sources():
    why = _why(_report())
    assert why["check"] == "numbers_match" and why["metrics"][0]["formula"]
    assert [s["title"] for s in why["sources"]] == ["Prices"]


def test_problems_are_reported():
    assert _why(_report(text="RSI is 55.5."))["check"] == "numbers_unmatched"
    assert _why(_report(evidence=()))["check"] == "no_evidence"
    assert _why(_report(evidence=("sma_50",)))["missing"] == ["sma_50"]


def test_original_is_not_modified_and_old_reports_work():
    report = _report()
    add_explanations(report)
    assert "explanation" not in report["sections"][0]["items"][0]
    assert add_explanations({})["sections"] == []
