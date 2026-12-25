"""Final Sprint Phase 3B tests for Historical Report Comparison & Integrated Ask Copilot."""

import copy
import datetime
from pathlib import Path
from fastapi.testclient import TestClient

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.gemini_service import gemini_service


def _register_and_login(client: TestClient, email: str, name: str, password: str = "StrongPass!2026") -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "accepted_terms": True,
        },
    )
    assert reg.status_code in (200, 201), reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client.cookies.get("equitylens_csrf") or ""


def _build_consolidated_payload(
    *,
    ticker: str,
    company_name: str,
    analysis_period: str,
    reporting_period: str,
    operating_margin: float,
    gross_margin: float | None,
    debt_to_equity: float,
    pe_ratio: float,
    fund_verdict: str,
    fund_score: int,
    tech_bias: str,
    rsi_14: float,
    close_price: float,
    sent_label: str,
    sent_score: float,
    risk_level: str,
    risk_score: int,
    vol_20d: float,
    max_dd: float,
    var_95: float,
    conflicts: list,
    meth_risk: str = "risk-v2",
) -> dict:
    return {
        "report_schema_version": "1.0",
        "company_and_context": {
            "company_name": company_name,
            "ticker": ticker,
            "exchange": "NSE",
            "sector": "Energy",
            "latest_market_price": close_price,
            "latest_price_date": "2026-12-10",
            "analysis_period": analysis_period,
            "snapshot_capture_time": "2026-12-10T10:00:00+00:00",
            "workflow_input_snapshot_id": f"snap-{ticker}-{analysis_period}",
            "research_completion_status": "COMPLETED",
            "report_generated_at": "2026-12-10T10:01:00+00:00",
        },
        "executive_summary": {
            "narrative": f"Grounded executive summary for {ticker}.",
            "integrated_interpretation": "Deterministic synthesis.",
            "ai_available": False,
            "model_name": "None",
            "analysis_mode": "DETERMINISTIC_SUPERVISOR_SYNTHESIS",
        },
        "fundamental_analysis": {
            "execution_status": "COMPLETED",
            "verdict": fund_verdict,
            "score_100": fund_score,
            "reporting_period": reporting_period,
            "calculation_details": {"statement_scope": "CONSOLIDATED"},
            "key_ratios": {
                "operating_margin": {"value": operating_margin, "formatted": f"{operating_margin:.2f}%"},
                "gross_profit_margin": (
                    {"value": gross_margin, "formatted": f"{gross_margin:.2f}%"}
                    if gross_margin is not None
                    else {"value": None, "formatted": "Not Available", "unavailable_reason": "Not disclosed"}
                ),
                "debt_to_equity": {"value": debt_to_equity, "formatted": f"{debt_to_equity:.2f}"},
                "pe_ratio": {"value": pe_ratio, "formatted": f"{pe_ratio:.2f}x"},
            },
        },
        "technical_analysis": {
            "execution_status": "COMPLETED",
            "bias": tech_bias,
            "price_basis": "ADJUSTED_CLOSE",
            "records_analyzed": 250 if analysis_period == "1y" else 125,
            "indicators": {
                "close": close_price,
                "rsi_14": rsi_14,
                "macd": 4.25,
                "sma_50": close_price - 20.0,
                "sma_200": close_price - 45.0,
            },
        },
        "news_and_sentiment_analysis": {
            "execution_status": "COMPLETED",
            "overall_sentiment": sent_label,
            "sentiment_score": sent_score,
            "metrics": {"analyzed_articles_count": 6},
        },
        "risk_assessment": {
            "execution_status": "COMPLETED",
            "risk_level": risk_level,
            "risk_score": risk_score,
            "overall_recommendation": "Balanced risk posture.",
            "quantitative_metrics": {
                "volatility_20d_pct": vol_20d,
                "max_drawdown_pct": max_dd,
                "var_95_daily_pct": var_95,
            },
        },
        "cross_agent_findings": {
            "conflicts_count": len(conflicts),
            "conflicts": conflicts,
            "divergence_explanation": "Rule-based conflict audit.",
        },
        "research_conclusion": {
            "key_strengths": [{"text": "Verified profitability.", "evidence_ids": ["metric:operating_margin"]}],
            "key_concerns": [{"text": "Monitor volatility.", "evidence_ids": ["metric:volatility_20d_pct"]}],
            "uncertainties_and_monitoring": [{"text": "Metadata-only filings.", "evidence_ids": ["limitation:documents_metadata_only"]}],
            "narrative": "Deterministic conclusion.",
            "advisory_disclaimer": "Not investment advice.",
        },
        "evidence_and_limitations": {
            "methodology_versions": {
                "FUNDAMENTAL": "fund-v2",
                "TECHNICAL": "tech-v2",
                "NEWS_SENTIMENT": "news-v2",
                "RISK": meth_risk,
            },
            "source_transparency": {
                "corporate_documents": {"substantive_extracted_count": 0},
            },
        },
    }


def test_comparison_and_assistant_contract_invariants():
    # Verified without coupling regression tests to generated Markdown filenames (Phase 3C Section 17C)
    from backend.app.schemas.assistant import ALLOWED_INTENTS
    from backend.app.api.routes import workflows as wf_routes
    assert "REPORT_COMPARISON" in ALLOWED_INTENTS
    route_paths = [str(getattr(r, "path", "")) for r in wf_routes.router.routes]
    cmp_idx = next(i for i, p in enumerate(route_paths) if p.endswith("/compare"))
    wf_idx = next(i for i, p in enumerate(route_paths) if p.endswith("/{workflow_id}"))
    assert cmp_idx < wf_idx


def test_two_report_deterministic_comparison_and_safeguards(monkeypatch):
    # Ensure zero Gemini calls happen during comparison
    def _forbid_gemini(**kwargs):
        raise AssertionError("Gemini must NOT be invoked during deterministic report comparison!")

    monkeypatch.setattr(gemini_service, "call_structured_interpretation", _forbid_gemini)

    client_a = TestClient(app, headers={"Origin": "http://testserver"})
    client_b = TestClient(app, headers={"Origin": "http://testserver"})
    _register_and_login(client_a, "cmp_a@example.com", "Compare User A")
    _register_and_login(client_b, "cmp_b@example.com", "Compare User B")

    rep_prev = _build_consolidated_payload(
        ticker="RELIANCE",
        company_name="Reliance Industries Limited",
        analysis_period="1y",
        reporting_period="TTM (ending FY25)",
        operating_margin=14.20,
        gross_margin=None,
        debt_to_equity=0.45,
        pe_ratio=24.10,
        fund_verdict="NEUTRAL",
        fund_score=58,
        tech_bias="NEUTRAL",
        rsi_14=48.50,
        close_price=1240.0,
        sent_label="NEUTRAL",
        sent_score=0.04,
        risk_level="LOW",
        risk_score=31,
        vol_20d=16.50,
        max_dd=-12.00,
        var_95=-1.60,
        conflicts=[],
        meth_risk="risk-v1",
    )
    rep_next = _build_consolidated_payload(
        ticker="RELIANCE",
        company_name="Reliance Industries Limited",
        analysis_period="6mo",
        reporting_period="TTM (ending Q2 FY26)",
        operating_margin=15.65,
        gross_margin=32.40,
        debt_to_equity=0.52,
        pe_ratio=26.30,
        fund_verdict="STRONG",
        fund_score=68,
        tech_bias="BULLISH",
        rsi_14=56.25,
        close_price=1310.0,
        sent_label="NEUTRAL",
        sent_score=0.09,
        risk_level="MODERATE",
        risk_score=44,
        vol_20d=22.80,
        max_dd=-15.50,
        var_95=-2.10,
        conflicts=[
            {
                "conflict_type": "RISK_VS_BULLISH_MOMENTUM",
                "participating_agents": ["RISK", "TECHNICAL"],
                "explanation": "Higher volatility while technical bias turned bullish.",
                "significance": "MODERATE",
            }
        ],
        meth_risk="risk-v2",
    )
    rep_tcs = _build_consolidated_payload(
        ticker="TCS",
        company_name="Tata Consultancy Services Limited",
        analysis_period="1y",
        reporting_period="TTM",
        operating_margin=24.0,
        gross_margin=40.0,
        debt_to_equity=0.08,
        pe_ratio=28.0,
        fund_verdict="STRONG",
        fund_score=74,
        tech_bias="NEUTRAL",
        rsi_14=50.0,
        close_price=4000.0,
        sent_label="NEUTRAL",
        sent_score=0.01,
        risk_level="LOW",
        risk_score=28,
        vol_20d=15.0,
        max_dd=-10.0,
        var_95=-1.4,
        conflicts=[],
    )

    with SessionLocal() as db:
        user_a = db.query(models.User).filter(models.User.email == "cmp_a@example.com").first()
        user_b = db.query(models.User).filter(models.User.email == "cmp_b@example.com").first()
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        assert user_a and user_b and rel and tcs

        now = datetime.datetime.now(datetime.timezone.utc)
        for uid, wf_id, stock_obj, period, rep, gen_at, persisted, status in [
            (user_a.id, "wf-cmp-rel-1", rel, "1y", copy.deepcopy(rep_prev), now - datetime.timedelta(days=10), True, "COMPLETED"),
            (user_a.id, "wf-cmp-rel-2", rel, "6mo", copy.deepcopy(rep_next), now - datetime.timedelta(days=1), True, "COMPLETED"),
            (user_a.id, "wf-cmp-tcs-1", tcs, "1y", copy.deepcopy(rep_tcs), now - datetime.timedelta(days=2), True, "COMPLETED"),
            (user_a.id, "wf-cmp-unready", rel, "1y", None, now, False, "FAILED"),
            (user_b.id, "wf-cmp-userb", rel, "1y", copy.deepcopy(rep_prev), now - datetime.timedelta(days=3), True, "COMPLETED"),
        ]:
            db.add(models.WorkflowExecution(
                workflow_id=wf_id,
                user_id=uid,
                stock_id=stock_obj.id,
                analysis_period=period,
                execution_status=status,
                is_report_persisted=persisted,
                consolidated_report=rep,
                report_generated_at=gen_at,
            ))
        db.commit()

    try:
        # 1. Valid same-company comparison
        res = client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-rel-2"},
        )
        assert res.status_code == 200, res.text
        body = res.json()

        assert body["chronological_order"] is True
        assert body["compatibility"]["is_fully_compatible"] is False
        warn_codes = {w["code"] for w in body["compatibility"]["warnings"]}
        assert "ANALYSIS_PERIOD_MISMATCH" in warn_codes
        assert "METHODOLOGY_VERSION_CHANGED" in warn_codes
        assert "REPORTING_PERIOD_SHIFT" in warn_codes

        metrics_by_key = {m["metric_key"]: m for m in body["metric_comparisons"]}
        # Compatible module (Fundamental fund-v2, CONSOLIDATED): computes +1.45 pp favorably
        op = metrics_by_key["operating_margin"]
        assert op["unit_kind"] == "PERCENT_POINTS"
        assert op["delta_value"] == 1.45
        assert op["delta_formatted"] == "+1.45 pp"
        assert op["direction_tone"] == "POSITIVE"

        # Incompatible methodology + analysis period (Phase 3C Section 17A): BLOCKS misleading deltas
        vol = metrics_by_key["volatility_20d_pct"]
        assert vol["availability_status"] == "INCOMPATIBLE_BLOCKED"
        assert vol["delta_value"] is None
        assert vol["delta_formatted"] == "Not Comparable"
        assert vol["direction_tone"] == "NOT_APPLICABLE"

        rscore = metrics_by_key["risk_score"]
        assert rscore["availability_status"] == "INCOMPATIBLE_BLOCKED"
        assert rscore["delta_value"] is None

        rsi = metrics_by_key["rsi_14"]
        assert rsi["availability_status"] == "INCOMPATIBLE_BLOCKED"
        assert rsi["delta_value"] is None

        # Unavailable in baseline, present in subsequent -> never coerced to zero!
        gm = metrics_by_key["gross_profit_margin"]
        assert gm["availability_status"] == "NEWLY_AVAILABLE"
        assert gm["delta_value"] is None
        assert gm["delta_formatted"] == "Not Comparable"
        assert "Gross Margin" in body["newly_available_metrics"]

        # Compatible comparison check: identical period + methodology yields accurate risk & RSI semantics
        rep_compat = copy.deepcopy(rep_next)
        rep_compat["company_and_context"]["analysis_period"] = "1y"
        rep_compat["evidence_and_limitations"]["methodology_versions"]["RISK"] = "risk-v1"
        with SessionLocal() as db:
            ua = db.query(models.User).filter(models.User.email == "cmp_a@example.com").first()
            rel_s = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
            db.add(models.WorkflowExecution(
                workflow_id="wf-cmp-rel-compat",
                user_id=ua.id,
                stock_id=rel_s.id,
                analysis_period="1y",
                execution_status="COMPLETED",
                is_report_persisted=True,
                consolidated_report=rep_compat,
                report_generated_at=datetime.datetime.now(datetime.timezone.utc),
            ))
            db.commit()
        compat_res = client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-rel-compat"},
        )
        assert compat_res.status_code == 200, compat_res.text
        cm = {m["metric_key"]: m for m in compat_res.json()["metric_comparisons"]}
        assert cm["volatility_20d_pct"]["delta_value"] == 6.3
        assert cm["volatility_20d_pct"]["direction_tone"] == "NEGATIVE"
        assert cm["risk_score"]["delta_value"] == 13.0
        assert cm["risk_score"]["direction_tone"] == "NEGATIVE"
        assert cm["rsi_14"]["delta_value"] == 7.75
        assert cm["rsi_14"]["direction_tone"] == "NEUTRAL"

        # Classification transitions & conflict diff
        cls_map = {c["agent"]: c for c in body["classification_changes"]}
        assert cls_map["FUNDAMENTAL"]["changed"] is True
        assert cls_map["FUNDAMENTAL"]["previous"] == "NEUTRAL"
        assert cls_map["FUNDAMENTAL"]["next"] == "STRONG"
        assert body["cross_agent_conflict_diff"]["previous_count"] == 0
        assert body["cross_agent_conflict_diff"]["next_count"] == 1
        assert len(body["cross_agent_conflict_diff"]["added"]) == 1

        # Verify historical persisted JSONB payloads remained untouched
        with SessionLocal() as db:
            r1 = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.workflow_id == "wf-cmp-rel-1").first()
            r2 = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.workflow_id == "wf-cmp-rel-2").first()
            assert r1.consolidated_report == rep_prev
            assert r2.consolidated_report == rep_next

        # 2. Cross-company comparison blocked (422)
        cross_res = client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-tcs-1"},
        )
        assert cross_res.status_code == 422

        # 3. Same-workflow comparison blocked (422)
        same_res = client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-rel-1"},
        )
        assert same_res.status_code == 422

        # 4. Non-owner workflow rejected (403)
        unauth_res = client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-userb"},
        )
        assert unauth_res.status_code == 403

        # 5. Unready/non-persisted workflow rejected (409) & nonexistent (404)
        assert client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-cmp-unready"},
        ).status_code == 409
        assert client_a.get(
            "/api/v1/research/workflows/compare",
            params={"previous_workflow_id": "wf-cmp-rel-1", "next_workflow_id": "wf-does-not-exist"},
        ).status_code == 404
    finally:
        with SessionLocal() as db:
            db.query(models.WorkflowExecution).filter(
                models.WorkflowExecution.workflow_id.in_([
                    "wf-cmp-rel-1", "wf-cmp-rel-2", "wf-cmp-rel-compat", "wf-cmp-tcs-1", "wf-cmp-unready", "wf-cmp-userb"
                ])
            ).delete(synchronize_session=False)
            db.commit()


def test_integrated_ask_copilot_validation_document_gating_and_two_report_tool(monkeypatch):
    assistant_rate_limiter.reset()
    gemini_calls = {"count": 0}

    def _mock_gemini(**kwargs):
        gemini_calls["count"] += 1
        return {
            "ai_available": False,
            "model_name": "None",
            "execution_status": "FALLBACK",
            "fallback_reason": "Deterministic test fallback",
            **(kwargs.get("fallback_data") or {}),
        }

    monkeypatch.setattr(gemini_service, "call_structured_interpretation", _mock_gemini)

    client_a = TestClient(app, headers={"Origin": "http://testserver"})
    client_b = TestClient(app, headers={"Origin": "http://testserver"})
    csrf_a = _register_and_login(client_a, "ask_a@example.com", "Ask User A")
    csrf_b = _register_and_login(client_b, "ask_b@example.com", "Ask User B")

    with SessionLocal() as db:
        user_a = db.query(models.User).filter(models.User.email == "ask_a@example.com").first()
        user_b = db.query(models.User).filter(models.User.email == "ask_b@example.com").first()
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert user_a and user_b and rel
        rel_id = rel.id

        # Create a restricted/metadata-only doc and a substantively extracted doc
        restricted_doc = models.FinancialDocument(
            stock_id=rel_id,
            document_type="Annual Report",
            title="Restricted Exchange Filing FY25",
            fiscal_year="2025",
            source_name="BSE",
            source_url="https://example.com/restricted.pdf",
            extraction_status="RESTRICTED",
            extracted_summary="",
        )
        substantive_doc = models.FinancialDocument(
            stock_id=rel_id,
            document_type="Quarterly Result",
            title="Extracted Q2 Results Summary",
            fiscal_year="2026",
            source_name="NSE",
            source_url="https://example.com/q2.pdf",
            extraction_status="SUCCESS",
            page_count=4,
            extracted_summary="Page 1 Excerpt: Consolidated quarterly revenue and operating margin performance verified directly from official Q2 filing text.",
        )
        title_echo_success_doc = models.FinancialDocument(
            stock_id=rel_id,
            document_type="Annual Report",
            title="Reliance Annual Report FY2025",
            fiscal_year="2025",
            source_name="BSE",
            source_url="https://example.com/title-echo.pdf",
            extraction_status="SUCCESS",
            extracted_summary="Reliance Annual Report FY2025",
        )
        db.add_all([restricted_doc, substantive_doc, title_echo_success_doc])

        rep1 = _build_consolidated_payload(
            ticker="RELIANCE", company_name="Reliance Industries Limited",
            analysis_period="1y", reporting_period="FY25",
            operating_margin=14.0, gross_margin=None, debt_to_equity=0.45, pe_ratio=24.0,
            fund_verdict="NEUTRAL", fund_score=58, tech_bias="NEUTRAL", rsi_14=49.0, close_price=1250.0,
            sent_label="NEUTRAL", sent_score=0.05, risk_level="LOW", risk_score=32,
            vol_20d=16.0, max_dd=-11.0, var_95=-1.5, conflicts=[],
        )
        rep2 = _build_consolidated_payload(
            ticker="RELIANCE", company_name="Reliance Industries Limited",
            analysis_period="1y", reporting_period="FY26",
            operating_margin=16.2, gross_margin=None, debt_to_equity=0.41, pe_ratio=23.5,
            fund_verdict="STRONG", fund_score=71, tech_bias="BULLISH", rsi_14=57.0, close_price=1320.0,
            sent_label="POSITIVE", sent_score=0.22, risk_level="LOW", risk_score=29,
            vol_20d=15.0, max_dd=-10.5, var_95=-1.4, conflicts=[],
        )
        now = datetime.datetime.now(datetime.timezone.utc)
        for uid, wf_id, rep, delta in [
            (user_a.id, "wf-ask-1", rep1, 5),
            (user_a.id, "wf-ask-2", rep2, 1),
            (user_b.id, "wf-ask-b-priv", rep1, 2),
        ]:
            db.add(models.WorkflowExecution(
                workflow_id=wf_id,
                user_id=uid,
                stock_id=rel_id,
                analysis_period="1y",
                execution_status="COMPLETED",
                is_report_persisted=True,
                consolidated_report=rep,
                report_generated_at=now - datetime.timedelta(days=delta),
            ))
        db.commit()
        restricted_doc_id = restricted_doc.id
        substantive_doc_id = substantive_doc.id
        title_echo_doc_id = title_echo_success_doc.id

    try:
        conv = client_a.post(
            "/api/v1/assistant/conversations",
            json={"title": "Phase 3B Contextual Verification", "context": {"stock_id": rel_id}},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert conv.status_code == 201, conv.text
        uid = conv.json()["conversation_uid"]

        # 1. Invalid metric_id must return 404 (strict backend allowlist validation)
        bad_metric = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Explain this metric.",
                "context": {"stock_id": rel_id, "metric_id": "fabricated_nonexistent_metric"},
                "idempotency_key": "ask-bad-metric",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert bad_metric.status_code == 404

        # 2. Cross-user secondary_workflow_id must return 403
        cross_wf = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Compare these reports.",
                "context": {
                    "page_id": "compare_reports",
                    "stock_id": rel_id,
                    "workflow_id": "wf-ask-2",
                    "secondary_workflow_id": "wf-ask-b-priv",
                    "is_historical": True,
                },
                "idempotency_key": "ask-cross-wf",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert cross_wf.status_code == 403

        # 3. Restricted/metadata-only document discloses limitation & does NOT invoke Gemini
        calls_before = gemini_calls["count"]
        doc_restr = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Summarize this corporate document.",
                "context": {"page_id": "financial_documents", "stock_id": rel_id, "document_id": restricted_doc_id},
                "idempotency_key": "ask-doc-restricted",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert doc_restr.status_code == 200, doc_restr.text
        assert gemini_calls["count"] == calls_before
        ans_r = doc_restr.json()["response"]["answer_text"].lower()
        assert "cannot summarize" in ans_r or "could not be extracted" in ans_r

        # 3b. Title/metadata echo even with extraction_status='SUCCESS' must NOT be treated as substantive (Section 17B)
        doc_echo = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Summarize this corporate document.",
                "context": {"page_id": "financial_documents", "stock_id": rel_id, "document_id": title_echo_doc_id},
                "idempotency_key": "ask-doc-title-echo",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert doc_echo.status_code == 200, doc_echo.text
        assert gemini_calls["count"] == calls_before
        assert "cannot summarize" in doc_echo.json()["response"]["answer_text"].lower()

        # 4. Substantively extracted document returns grounded excerpt
        doc_sub = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Summarize this corporate document.",
                "context": {"page_id": "financial_documents", "stock_id": rel_id, "document_id": substantive_doc_id},
                "idempotency_key": "ask-doc-sub",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert doc_sub.status_code == 200, doc_sub.text
        assert "Consolidated quarterly revenue" in doc_sub.json()["response"]["answer_text"]

        # 5. Two-report comparison via Copilot ("Explain What Changed")
        cmp_msg = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Explain what changed between these two reports.",
                "context": {
                    "page_id": "compare_reports",
                    "stock_id": rel_id,
                    "workflow_id": "wf-ask-2",
                    "secondary_workflow_id": "wf-ask-1",
                    "metric_id": "report_comparison",
                    "is_historical": True,
                },
                "idempotency_key": "ask-two-wf",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert cmp_msg.status_code == 200, cmp_msg.text
        cmp_resp = cmp_msg.json()["response"]
        assert cmp_resp["resolved_intent"] == "REPORT_COMPARISON"
        assert "wf-ask-1" in cmp_resp["answer_text"] and "wf-ask-2" in cmp_resp["answer_text"]
        assert "+2.20 pp" in cmp_resp["answer_text"] or "NEUTRAL to STRONG" in cmp_resp["answer_text"]
        ev_ids = {e["evidence_id"] for e in (cmp_resp.get("evidence_references") or [])}
        assert "workflow:wf-ask-1" in ev_ids and "workflow:wf-ask-2" in ev_ids
    finally:
        with SessionLocal() as db:
            db.query(models.WorkflowExecution).filter(
                models.WorkflowExecution.workflow_id.in_(["wf-ask-1", "wf-ask-2", "wf-ask-b-priv"])
            ).delete(synchronize_session=False)
            db.query(models.FinancialDocument).filter(
                models.FinancialDocument.id.in_([restricted_doc_id, substantive_doc_id, title_echo_doc_id])
            ).delete(synchronize_session=False)
            db.commit()
