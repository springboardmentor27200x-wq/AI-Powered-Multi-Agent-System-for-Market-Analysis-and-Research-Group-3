"""Focused Milestone 3 Supervisor Grounding, Report Persistence & Historical Retrieval Tests (stock_analyst_test)."""

import datetime
from fastapi.testclient import TestClient

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.auth_service import auth_service
from backend.app.services.data_service import data_service
from backend.app.services.db_health_service import run_automated_integrity_checks
from backend.app.services.gemini_service import GeminiService
from backend.app.services.orchestration import nodes as wf_nodes
from backend.app.services.orchestration.report_synthesis import (
    _build_evidence_registry,
    _validate_supervisor_synthesis,
    synthesize_supervisor_and_build_report,
)
from backend.app.services.orchestration.supervisor import research_supervisor_service


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _sample_contracts(fund_label="NEUTRAL", sent_label="NEUTRAL"):
    return {
        "FUNDAMENTAL": {
            "execution_status": "COMPLETED",
            "deterministic_classification": {"label": fund_label, "score_100": 64.4},
            "calculated_metrics": {
                "operating_margin": {"value": 16.5, "formatted": "16.50%"},
                "net_profit_margin": {"value": 7.1, "formatted": "7.10%"},
                "roe": {"value": 9.3, "formatted": "9.30%"},
                "roa": {"value": None, "formatted": "Provisional / Excluded", "is_provisional": True, "unavailable_reason": "Scope mismatch"},
                "debt_to_equity": {"value": 0.42, "formatted": "0.42x"},
                "current_ratio": {"value": 1.12, "formatted": "1.12x"},
                "revenue_growth": {"value": 7.1, "formatted": "7.10%"},
                "net_income_growth": {"value": 0.03, "formatted": "0.03%"},
                "pe_ratio": {"value": 26.8, "formatted": "26.80x"},
                "pb_ratio": {"value": 2.4, "formatted": "2.40x"},
            },
            "data_coverage_and_limitations": {"reporting_period": "FY2025-26 Consolidated", "limitations": ["ROA excluded due to NCI scope mismatch."]},
            "evidence_references": ["NSE consolidated financial statements (yfinance)"],
            "ai_available": True,
        },
        "TECHNICAL": {
            "execution_status": "COMPLETED",
            "deterministic_classification": {"label": "NEUTRAL"},
            "calculated_metrics": {"close": 1410.5, "rsi_14": 48.2, "sma_50": 1395.0, "sma_200": 1350.0},
            "data_coverage_and_limitations": {"price_basis": "Adjusted close", "records_analyzed": 250, "limitations": []},
            "evidence_references": ["Yahoo Finance adjusted EOD prices"],
            "ai_available": True,
        },
        "NEWS_SENTIMENT": {
            "execution_status": "COMPLETED",
            "deterministic_classification": {"label": sent_label, "sentiment_score": 0.05},
            "calculated_metrics": {"sentiment_score": 0.05, "analyzed_articles_count": 3},
            "data_coverage_and_limitations": {"recency_window_days": 90, "limitations": ["Headlines and short excerpts only."]},
            "evidence_references": ["article:101", "article:102"],
            "ai_available": True,
        },
        "RISK": {
            "execution_status": "COMPLETED",
            "deterministic_classification": {"label": "MODERATE", "risk_score": 39, "overall_recommendation": "MODERATE RISK"},
            "calculated_metrics": {"risk_score": 39, "volatility_20d_pct": 18.4, "max_drawdown_pct": 16.2, "var_95_daily_pct": 1.85},
            "data_coverage_and_limitations": {"limitations": ["Rule-based quantitative risk indicator."]},
            "evidence_references": ["Historical volatility & drawdown calculations"],
            "ai_available": True,
        },
    }


def _sample_provenance(substantive_doc=False):
    docs = [
        {
            "id": 11,
            "evidence_id": "doc:11",
            "document_type": "ANNUAL_REPORT",
            "title": "FY2026 Filing Placeholder",
            "fiscal_year": "2026",
            "reporting_period": "FY2025-26",
            "published_at": "2026-04-20",
            "source_url": "https://example.com/filing-2026.pdf",
            "extraction_status": "SUCCESS",
            "page_count": 120 if substantive_doc else None,
            "extracted_summary_len": 450 if substantive_doc else 78,
            "is_substantive_extraction": substantive_doc,
            "content_classification": "SUBSTANTIVE_EXTRACTION" if substantive_doc else "METADATA_PLACEHOLDER",
        }
    ]
    news = [
        {
            "id": 101,
            "evidence_id": "article:101",
            "headline": "Reliance announces quarterly financial board meeting date",
            "excerpt": "Board will review quarterly financial statements next week.",
            "source_name": "Exchange Wire",
            "source_url": "https://example.com/news-101",
            "published_at": "2026-11-20T10:00:00+00:00",
        }
    ]
    return {
        "financial_metrics_sources": {"metrics_row_count": 10, "periods": [{"reporting_period": "FY2025-26"}]},
        "market_price_meta": {"source": "yfinance", "earliest_date": "2025-11-25", "latest_date": "2026-11-25", "all_prices_count": 250, "sliced_prices_count": 250},
        "documents_inventory": docs,
        "analyzed_news_inventory": news,
        "news_funnel": {"raw_collected": 4, "unique_collected": 3, "eligible_recent": 3, "analyzed_count": 1},
    }


def _base_valid_synthesis(div_text=None):
    return {
        "ai_available": True,
        "model_name": "gemini-test",
        "executive_summary": (
            "Reliance shows NEUTRAL fundamentals (64.4/100) in FY2025-26 with operating margin 16.50%, net margin 7.10%, "
            "ROE 9.30%, D/E 0.42x, and P/E 26.80x. Technical momentum is NEUTRAL (RSI-14 48.2, close ₹1410.5) and "
            "90-day News Sentiment is NEUTRAL (0.05 across 3 articles) with MODERATE risk (39/100; 18.4% 20d volatility). "
            "Corporate filing records lack extracted PDF text."
        ),
        "integrated_interpretation": (
            "No rule-based cross-agent conflicts were detected across fiscal statements, EOD price trends, and trailing 90-day news headlines."
        ),
        "divergence_explanation": div_text or (
            "No rule-based cross-agent conflicts were detected across the four specialist lenses; each captures a distinct analytical horizon."
        ),
        "key_strengths": [
            {"text": "Operating profitability stands at 16.50% alongside ROE of 9.30% in FY2025-26.", "evidence_ids": ["metric:operating_margin", "metric:roe"]},
        ],
        "key_concerns": [
            {"text": "Valuation trades at P/E 26.80x while historical maximum drawdown reached 16.2%.", "evidence_ids": ["metric:pe_ratio", "metric:max_drawdown_pct"]},
        ],
        "uncertainties_and_monitoring": [
            {"text": "Stored corporate filing entries are metadata placeholders without extracted PDF text.", "evidence_ids": ["limitation:documents_metadata_only"]},
        ],
        "conclusion_narrative": (
            "Quantitative inputs point to balanced fundamental, technical, and sentiment postures under MODERATE historical volatility, "
            "with open gaps requiring direct primary-filing review."
        ),
    }


def test_supervisor_validation_rejects_ungrounded_claims_and_contradictions():
    contracts = _sample_contracts(fund_label="NEUTRAL", sent_label="NEUTRAL")
    prov = _sample_provenance(substantive_doc=False)
    registry, corpus, _ = _build_evidence_registry(contracts, [], source_provenance=prov)

    # Sanity check valid grounded payload passes
    ok, reason = _validate_supervisor_synthesis(_base_valid_synthesis(), contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is True, f"Valid grounded synthesis failed: {reason}"

    # 1. Institutional accumulation hallucination
    bad_inst = _base_valid_synthesis()
    bad_inst["integrated_interpretation"] += " Price structure suggests institutional accumulation without excessive speculative froth."
    ok, reason = _validate_supervisor_synthesis(bad_inst, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "institutional" in reason.lower()

    # 2. Cash flow claim without cash-flow metrics
    bad_cf = _base_valid_synthesis()
    bad_cf["key_strengths"][0]["text"] = "Robust operating cash flow generation supports ongoing liquidity."
    ok, reason = _validate_supervisor_synthesis(bad_cf, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "cash flow" in reason.lower()

    # 3. Strong balance sheet claim when Fundamental verdict is NEUTRAL
    bad_bs = _base_valid_synthesis()
    bad_bs["key_strengths"][0]["text"] = "Strong balance sheet structure limits downside risk."
    ok, reason = _validate_supervisor_synthesis(bad_bs, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "strong balance sheet" in reason.lower()

    # 4. Zero conflicts contradicted by divergence narrative
    bad_div = _base_valid_synthesis(div_text="This divergence between long-term structural optimism and short-term technical weakness requires attention.")
    ok, reason = _validate_supervisor_synthesis(bad_div, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "divergence" in reason.lower()

    # 5. Ungrounded segment prior (O2C / consumer-facing verticals) not present in news/filings
    bad_seg = _base_valid_synthesis()
    bad_seg["key_strengths"][0]["text"] = "Steady expansion in consumer-facing verticals offsets oil-to-chemicals cyclicality."
    ok, reason = _validate_supervisor_synthesis(bad_seg, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False

    # 6. Invalid / nonexistent or provisional ROA evidence ID
    bad_eid = _base_valid_synthesis()
    bad_eid["key_strengths"][0]["evidence_ids"] = ["metric:roa"]  # ROA was marked provisional -> excluded!
    ok, reason = _validate_supervisor_synthesis(bad_eid, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "metric:roa" in reason

    # 7. Invented percentage claim
    bad_pct = _base_valid_synthesis()
    bad_pct["executive_summary"] += " Projected margin expansion of 47.5% is anticipated."
    ok, reason = _validate_supervisor_synthesis(bad_pct, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "47.5" in reason

    # 8. False-unavailability hallucination when quantitative metrics exist
    bad_unavail = _base_valid_synthesis()
    bad_unavail["executive_summary"] = "Quantitative financial metrics including operating margin, roe, and pe ratio are currently unavailable due to coverage constraints."
    ok, reason = _validate_supervisor_synthesis(bad_unavail, contracts=contracts, conflicts=[], evidence_registry=registry, corpus_text_lower=corpus)
    assert ok is False and "unavailable" in reason.lower()


def test_source_transparency_distinguishes_metadata_placeholders_from_substantive_docs(monkeypatch):
    _disable_gemini(monkeypatch)
    contracts = _sample_contracts()
    prov_meta = _sample_provenance(substantive_doc=False)

    rep, ai_used, _, _ = synthesize_supervisor_and_build_report(
        stock_identity={"company_name": "Reliance Industries Limited", "ticker": "RELIANCE", "exchange": "NSE", "latest_price": 1410.5, "latest_price_date": "2026-11-25"},
        analysis_period="1y",
        snapshot_capture_time="2026-12-09T10:00:00+00:00",
        workflow_input_snapshot_id="snap-test-123",
        workflow_status="COMPLETED",
        contracts=contracts,
        conflicts=[],
        agent_statuses={"FUNDAMENTAL": {"status": "COMPLETED"}, "TECHNICAL": {"status": "COMPLETED"}, "NEWS_SENTIMENT": {"status": "COMPLETED"}, "RISK": {"status": "COMPLETED"}},
        linked_result_ids={"FUNDAMENTAL": 1, "TECHNICAL": 2, "NEWS_SENTIMENT": 3, "RISK": 4},
        methodology_versions={"SUPERVISOR": "sup-v2-grounded"},
        errors=[],
        warnings=[],
        use_gemini=False,
        source_provenance=prov_meta,
    )

    st = rep["evidence_and_limitations"]["source_transparency"]
    assert st["documents"]["stored_count"] == 1
    assert st["documents"]["retrieved_status_count"] == 1
    assert st["documents"]["substantively_extracted_count"] == 0
    assert st["documents"]["metadata_placeholder_count"] == 1
    assert "grounded in verified filings" not in rep["research_conclusion"]["advisory_disclaimer"].lower()
    assert "16.50%" in rep["executive_summary"]["narrative"]
    assert "0.42x" in rep["executive_summary"]["narrative"]
    assert "18.4%" in rep["executive_summary"]["narrative"]
    # Key strengths must contain grounded evidence objects with valid registry keys
    first_ks = rep["research_conclusion"]["key_strengths"][0]
    assert isinstance(first_ks, dict) and first_ks["evidence_ids"]
    reg = rep["evidence_and_limitations"]["evidence_registry"]
    for eid in first_ks["evidence_ids"]:
        assert eid in reg


def test_atomic_report_persistence_failure_prevents_completed_status_and_admin_endpoints(
    auth_client, admin_client, monkeypatch
):
    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock = None
    other_user = None
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert stock is not None

        # 1. Simulate failed report commit on first COMPLETED transition inside persist_report_node
        orig_merge = wf_nodes.merge_workflow_progress
        fail_state = {"tripped": False}

        def _failing_once_merge(wf_id, **kwargs):
            if not fail_state["tripped"] and kwargs.get("consolidated_report") is not None:
                fail_state["tripped"] = True
                return False
            return orig_merge(wf_id, **kwargs)

        monkeypatch.setattr(wf_nodes, "merge_workflow_progress", _failing_once_merge)

        wf_fail = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="atomic-persist-fail-test",
            run_sync=True,
        )
        assert fail_state["tripped"] is True
        assert wf_fail.execution_status == "FAILED"
        assert wf_fail.is_report_persisted is False
        assert wf_fail.consolidated_report is None

        # Restore genuine merge and run real persisted workflow
        monkeypatch.setattr(wf_nodes, "merge_workflow_progress", orig_merge)
        wf_ok = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="atomic-persist-ok-test",
            run_sync=True,
        )
        assert wf_ok.execution_status == "COMPLETED", (
            f"Expected COMPLETED, got {wf_ok.execution_status}; errors={wf_ok.errors}; nodes={wf_ok.node_statuses}"
        )
        assert wf_ok.is_report_persisted is True
        assert wf_ok.execution_duration_ms is not None and wf_ok.execution_duration_ms >= 0
        assert wf_ok.report_generated_at is not None
        assert wf_ok.consolidated_report is not None

        # 2. Historical retrieval preserves exact snapshot without rerunning Gemini or creating duplicate tasks
        task_count_before = db.query(models.ResearchTask).filter(models.ResearchTask.user_id == analyst.id).count()
        reopen_1 = auth_client.get(f"/api/v1/research/workflows/{wf_ok.workflow_id}")
        assert reopen_1.status_code == 200
        d1 = reopen_1.json()
        assert d1["is_report_persisted"] is True
        assert d1["consolidated_report"]["company_and_context"]["workflow_input_snapshot_id"] == wf_ok.workflow_input_snapshot_id

        # Switch active company to TCS and reopen Reliance report again -> snapshot remains unchanged!
        sel_tcs = auth_client.post("/api/v1/stocks/select?ticker=TCS&exchange=NSE&source_surface=STOCK_EXPLORER")
        assert sel_tcs.status_code == 200
        reopen_2 = auth_client.get(f"/api/v1/research/workflows/{wf_ok.workflow_id}")
        assert reopen_2.status_code == 200
        assert reopen_2.json()["consolidated_report"]["company_and_context"]["ticker"] == "RELIANCE"
        task_count_after = db.query(models.ResearchTask).filter(models.ResearchTask.user_id == analyst.id).count()
        assert task_count_after == task_count_before

        # 3. Cross-user authorization blocks another user
        other_user = models.User(
            full_name="Other Analyst",
            email="other_ground@test.local",
            password_hash=auth_service.hash_password("SecurePassphrase!2026"),
            role="USER",
            is_active=True,
        )
        db.add(other_user)
        db.commit()
        db.refresh(other_user)

        other_client = TestClient(app, headers={"Origin": "http://testserver"})
        assert other_client.post("/api/v1/auth/login", json={"email": "other_ground@test.local", "password": "SecurePassphrase!2026"}).status_code == 200
        assert other_client.get(f"/api/v1/research/workflows/{wf_ok.workflow_id}").status_code == 403

        # 4. Admin overview & paginated workflows + DB integrity checks reflect persisted state accurately
        ov_resp = admin_client.get("/api/v1/admin/overview")
        assert ov_resp.status_code == 200
        assert ov_resp.json()["counts"]["persisted_reports"] >= 1

        wf_admin = admin_client.get("/api/v1/admin/workflows?limit=20&offset=0")
        assert wf_admin.status_code == 200
        wf_items = {it["workflow_id"]: it for it in wf_admin.json()["items"]}
        assert wf_items[wf_ok.workflow_id]["is_report_persisted"] is True
        assert wf_items[wf_fail.workflow_id]["is_report_persisted"] is False

        health = run_automated_integrity_checks(db)
        wf_chk = next(c for c in health["checks"] if c["check_id"] == "comprehensive_workflow_integrity")
        assert wf_chk["status"] == "PASS"

        # Clean up our test workflow rows
        for wf_row in (wf_fail, wf_ok):
            t = db.query(models.ResearchTask).filter(models.ResearchTask.id == wf_row.research_task_id).first()
            db.delete(wf_row)
            if t:
                db.delete(t)
        db.commit()
    finally:
        if other_user:
            db.delete(other_user)
            db.commit()
        db.close()
