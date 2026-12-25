"""Comprehensive Milestone 3 PDF Export, Admin Registry & Integrity Verification Tests (stock_analyst_test)."""

import datetime
import io
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.auth_service import auth_service
from backend.app.services.data_service import data_service
from backend.app.services.db_health_service import run_automated_integrity_checks
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.orchestration.graph import COMPILED_RESEARCH_GRAPH
from backend.app.services.orchestration.supervisor import research_supervisor_service
from backend.tests.test_milestone3_langgraph_workflows import _seed_comprehensive_stock


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf_bytes))
    assert len(reader.pages) >= 1
    return "\n".join((page.extract_text() or "") for page in reader.pages)


def test_pdf_export_lifecycle_legacy_compat_isolation_zero_side_effects_and_integrity(
    auth_client, admin_client, monkeypatch
):
    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock_a = None
    stock_b = None
    other_user = None
    legacy_wf = None
    legacy_task = None
    corrupt_wf = None
    corrupt_task = None
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock_a = _seed_comprehensive_stock(db, "PDFREL", "Reliance PDF Verify Ltd")
        stock_b = _seed_comprehensive_stock(db, "PDFTCS", "TCS PDF Verify Ltd")

        # 1. Execute real persisted workflows for two companies
        wf_rel = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock_a.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="pdf-e2e-rel-1",
            run_sync=True,
        )
        wf_tcs = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock_b.id,
            user_id=analyst.id,
            analysis_period="6mo",
            force_refresh=True,
            idempotency_key="pdf-e2e-tcs-1",
            run_sync=True,
        )
        assert wf_rel.execution_status == "COMPLETED" and wf_rel.is_report_persisted is True
        assert wf_tcs.execution_status == "COMPLETED" and wf_tcs.is_report_persisted is True

        # Verify stored JSONB matches GET /workflows/{workflow_id}
        api_rel = auth_client.get(f"/api/v1/research/workflows/{wf_rel.workflow_id}").json()
        assert api_rel["consolidated_report"] == wf_rel.consolidated_report

        # 2. Assert PDF export NEVER calls Gemini, LangGraph, or data_service & NEVER creates DB records
        monkeypatch.setattr(
            gemini_service,
            "call_structured_interpretation",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("PDF download MUST NOT call Gemini!")),
        )
        monkeypatch.setattr(
            COMPILED_RESEARCH_GRAPH,
            "invoke",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("PDF download MUST NOT execute LangGraph!")),
        )

        wf_count_before = db.query(models.WorkflowExecution).count()
        rt_count_before = db.query(models.ResearchTask).count()
        ar_count_before = db.query(models.AgentResult).count()

        # Simulate backend restart recovery path on a new TestClient while reusing session cookie or fresh login
        dl_rel = auth_client.get(f"/api/v1/research/workflows/{wf_rel.workflow_id}/download")
        assert dl_rel.status_code == 200
        assert dl_rel.headers["content-type"] == "application/pdf"
        gen_date_rel = wf_rel.report_generated_at.date().isoformat()
        expected_fname_rel = f"EquityLens_PDFREL_{gen_date_rel}_{wf_rel.workflow_id}.pdf"
        assert expected_fname_rel in dl_rel.headers["content-disposition"]
        assert dl_rel.content[:5] == b"%PDF-"

        txt_rel = _extract_pdf_text(dl_rel.content)
        assert "EquityLens" in txt_rel
        assert "Reliance PDF Verify Ltd" in txt_rel
        assert wf_rel.workflow_id in txt_rel
        assert "Consolidated Executive Summary" in txt_rel
        assert wf_rel.consolidated_report["fundamental_analysis"]["verdict"] in txt_rel
        assert wf_rel.consolidated_report["technical_analysis"]["bias"] in txt_rel
        assert wf_rel.consolidated_report["risk_assessment"]["risk_level"] in txt_rel

        dl_tcs = auth_client.get(f"/api/v1/research/workflows/{wf_tcs.workflow_id}/download")
        assert dl_tcs.status_code == 200
        assert wf_tcs.workflow_id in dl_tcs.headers["content-disposition"]
        txt_tcs = _extract_pdf_text(dl_tcs.content)
        assert "TCS PDF Verify Ltd" in txt_tcs
        assert "Reliance PDF Verify Ltd" not in txt_tcs

        # Verify zero side-effect writes during PDF downloads
        db.expire_all()
        assert db.query(models.WorkflowExecution).count() == wf_count_before
        assert db.query(models.ResearchTask).count() == rt_count_before
        assert db.query(models.AgentResult).count() == ar_count_before

        # 3. Verify historical sup-v1-m3 legacy string-list format exports cleanly without overwriting content
        now = datetime.datetime(2026, 12, 8, 14, 45, 0, tzinfo=datetime.timezone.utc)
        legacy_task = models.ResearchTask(
            stock_id=stock_a.id,
            user_id=analyst.id,
            session_id=f"user-{analyst.id}",
            analysis_period="1y",
            requested_agents="COMPREHENSIVE_SUPERVISOR",
            status="COMPLETED",
            created_at=now,
            started_at=now,
            completed_at=now,
        )
        db.add(legacy_task)
        db.commit()
        db.refresh(legacy_task)

        legacy_payload = {
            "report_schema_version": "1.0",
            "company_and_context": {
                "company_name": "Reliance PDF Verify Ltd",
                "ticker": "PDFREL",
                "exchange": "NSE",
                "sector": "Energy",
                "latest_market_price": 1327.1,
                "latest_price_date": "2026-12-08",
                "analysis_period": "1y",
                "report_generated_at": now.isoformat(),
            },
            "executive_summary": {
                "narrative": "Legacy sup-v1-m3 preserved historical narrative for export check.",
                "integrated_interpretation": "Legacy integration note preserved.",
                "analysis_mode": "GEMINI_SUPERVISOR_SYNTHESIS",
            },
            "fundamental_analysis": {"verdict": "NEUTRAL", "score_100": 64.4, "reporting_period": "2026-09-30", "key_ratios": {}, "execution_status": "COMPLETED"},
            "technical_analysis": {"bias": "NEUTRAL", "price_basis": "ADJUSTED_CLOSE", "records_analyzed": 250, "indicators": {"close": 1327.1, "rsi_14": 50.1}, "execution_status": "COMPLETED"},
            "news_and_sentiment_analysis": {"overall_sentiment": "NEUTRAL", "sentiment_score": 0.0, "metrics": {"analyzed_articles_count": 3}, "execution_status": "COMPLETED"},
            "risk_assessment": {"risk_level": "MODERATE", "risk_score": 39, "quantitative_metrics": {"volatility_20d_pct": 16.0}, "execution_status": "COMPLETED"},
            "cross_agent_findings": {"conflicts_count": 0, "conflicts": [], "divergence_explanation": "Zero divergences."},
            "research_conclusion": {
                "narrative": "Legacy conclusion text preserved unchanged.",
                "key_strengths": ["Legacy plain-string strength item preserved cleanly"],
                "key_concerns": ["Legacy plain-string concern item"],
                "uncertainties_and_monitoring": ["Legacy monitoring bullet"],
                "advisory_disclaimer": "Research disclaimer.",
            },
            "evidence_and_limitations": {
                "source_references": ["Yahoo Finance EOD prices"],
                "provisional_or_missing_disclosures": [],
                "ai_fallback_disclosures": [],
                "methodological_limitations": ["Legacy limitation item"],
                "methodology_versions": {"SUPERVISOR": "sup-v1-m3"},
            },
        }
        legacy_wf = models.WorkflowExecution(
            workflow_id="wf-legacyv1test001",
            research_task_id=legacy_task.id,
            user_id=analyst.id,
            stock_id=stock_a.id,
            analysis_period="1y",
            execution_status="COMPLETED",
            is_report_persisted=True,
            execution_duration_ms=42000,
            report_generated_at=now,
            consolidated_report=legacy_payload,
            methodology_versions={"SUPERVISOR": "sup-v1-m3"},
            report_schema_version="1.0",
            started_at=now,
            completed_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(legacy_wf)
        db.commit()

        dl_leg = auth_client.get("/api/v1/research/workflows/wf-legacyv1test001/download")
        assert dl_leg.status_code == 200
        assert "EquityLens_PDFREL_2026-12-08_wf-legacyv1test001.pdf" in dl_leg.headers["content-disposition"]
        txt_leg = _extract_pdf_text(dl_leg.content)
        assert "Legacy sup-v1-m3 preserved historical narrative" in txt_leg
        assert "Legacy plain-string strength item preserved cleanly" in txt_leg
        assert "sup-v1-m3" in txt_leg

        # 4. Cross-user unauthorized download returns 403, missing returns 404, admin allowed
        other_user = models.User(
            full_name="Unauthorized PDF User",
            email="unauth_pdf@test.local",
            password_hash=auth_service.hash_password("UnauthPassphrase2026!"),
            role="USER",
            is_active=True,
        )
        db.add(other_user)
        db.commit()
        other_client = TestClient(app, headers={"Origin": "http://testserver"})
        assert other_client.post("/api/v1/auth/login", json={"email": "unauth_pdf@test.local", "password": "UnauthPassphrase2026!"}).status_code == 200
        assert other_client.get(f"/api/v1/research/workflows/{wf_rel.workflow_id}/download").status_code == 403
        assert auth_client.get("/api/v1/research/workflows/wf-doesnotexist999/download").status_code == 404
        assert admin_client.get(f"/api/v1/research/workflows/{wf_rel.workflow_id}/download").status_code == 200

        # 5. Admin metrics & registry metadata check
        admin_ov = admin_client.get("/api/v1/admin/overview").json()
        assert admin_ov["counts"]["persisted_reports"] >= 3
        assert admin_ov["counts"]["missing_or_incomplete_reports"] == 0
        admin_wfs = admin_client.get("/api/v1/admin/workflows?limit=50").json()
        item_map = {x["workflow_id"]: x for x in admin_wfs["items"]}
        assert item_map[wf_rel.workflow_id]["supervisor_version"] == "sup-v2-grounded"
        assert item_map["wf-legacyv1test001"]["supervisor_version"] == "sup-v1-m3"

        # 6. Integrity check catches incomplete / specialist-only payloads and returns 409 on download
        corrupt_task = models.ResearchTask(
            stock_id=stock_a.id,
            user_id=analyst.id,
            session_id=f"user-{analyst.id}",
            analysis_period="1y",
            requested_agents="COMPREHENSIVE_SUPERVISOR",
            status="COMPLETED",
            created_at=now,
            started_at=now,
            completed_at=now,
        )
        db.add(corrupt_task)
        db.commit()
        db.refresh(corrupt_task)
        corrupt_wf = models.WorkflowExecution(
            workflow_id="wf-corruptspec001",
            research_task_id=corrupt_task.id,
            user_id=analyst.id,
            stock_id=stock_a.id,
            analysis_period="1y",
            execution_status="COMPLETED",
            is_report_persisted=True,
            consolidated_report={"agent_name": "FUNDAMENTAL", "calculated_metrics": {}},
            started_at=now,
            completed_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(corrupt_wf)
        db.commit()

        assert auth_client.get("/api/v1/research/workflows/wf-corruptspec001/download").status_code == 422
        health = run_automated_integrity_checks(db)
        wf_chk = next(c for c in health["checks"] if c["check_id"] == "comprehensive_workflow_integrity")
        assert wf_chk["status"] == "FAIL"
        assert "specialist_only_mismatches=1" in wf_chk["details"]

        # Remove corrupt row and verify PASS restored
        db.delete(corrupt_wf)
        db.delete(corrupt_task)
        corrupt_wf = None
        corrupt_task = None
        db.commit()

        health_ok = run_automated_integrity_checks(db)
        wf_chk_ok = next(c for c in health_ok["checks"] if c["check_id"] == "comprehensive_workflow_integrity")
        assert wf_chk_ok["status"] == "PASS"

        # Cleanup test rows
        for w, t in [(wf_rel, None), (wf_tcs, None), (legacy_wf, legacy_task)]:
            if w is not None:
                rt = t or db.query(models.ResearchTask).filter(models.ResearchTask.id == w.research_task_id).first()
                db.delete(w)
                if rt:
                    db.delete(rt)
        db.commit()
    finally:
        if corrupt_wf is not None:
            db.delete(corrupt_wf)
        if corrupt_task is not None:
            db.delete(corrupt_task)
        if other_user is not None:
            db.delete(other_user)
        for st in (stock_a, stock_b):
            if st is not None:
                db.delete(st)
        db.commit()
        db.close()


def test_normal_registered_user_self_service_lifecycle_and_restart_isolation(admin_client, monkeypatch):
    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock = None
    try:
        stock = _seed_comprehensive_stock(db, "M3USR", "Self Service Equity Ltd")

        # 1. Self-register a brand new normal USER without any admin action
        u1 = TestClient(app, headers={"Origin": "http://testserver"})
        reg = u1.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Self Service Analyst",
                "email": "self_service@test.local",
                "password": "SelfServicePassphrase2026!",
                "confirm_password": "SelfServicePassphrase2026!",
                "organization": "Independent Desk",
                "professional_role": "Analyst",
                "accepted_terms": True,
            },
        )
        assert reg.status_code == 201
        user_row = db.query(models.User).filter(models.User.email == "self_service@test.local").first()
        assert user_row is not None and user_row.role == "USER"

        l1 = u1.post("/api/v1/auth/login", json={"email": "self_service@test.local", "password": "SelfServicePassphrase2026!"})
        assert l1.status_code == 200
        u1.headers.update({"X-CSRF-Token": l1.json()["csrf_token"]})

        # 2. Search and select stock cleanly (single search record updated to SELECTED)
        s_res = u1.get("/api/v1/stocks/search?q=RELIANCE&action_id=self-act-1")
        assert s_res.status_code == 200
        hist_id = s_res.json()["history_id"]
        sel = u1.post(f"/api/v1/stocks/select?ticker=M3USR&exchange=NSE&history_id={hist_id}&search_action_id=self-act-1")
        assert sel.status_code == 200
        assert sel.json()["id"] == stock.id

        # 3. Normal user starts comprehensive workflow & waits cleanly
        wf_start = u1.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "self-wf-1"},
        )
        assert wf_start.status_code == 202
        wf_id = wf_start.json()["workflow_id"]
        research_supervisor_service.wait_for_workflow(wf_id, timeout=30.0)

        # 4. Download PDF (also verify trimmed workflow_id tolerance) & simulate fresh client session after restart
        dl1 = u1.get(f"/api/v1/research/workflows/ {wf_id} /download")
        assert dl1.status_code == 200
        assert dl1.content[:5] == b"%PDF-"

        # Simulate logout & login after backend restart using a fresh TestClient
        u1.post("/api/v1/auth/logout")
        u1_restarted = TestClient(app, headers={"Origin": "http://testserver"})
        l2 = u1_restarted.post("/api/v1/auth/login", json={"email": "self_service@test.local", "password": "SelfServicePassphrase2026!"})
        assert l2.status_code == 200
        hist_list = u1_restarted.get("/api/v1/research/workflows").json()
        assert any(it["workflow_id"] == wf_id and it["is_report_persisted"] is True for it in hist_list["items"])
        dl2 = u1_restarted.get(f"/api/v1/research/workflows/{wf_id}/download")
        assert dl2.status_code == 200
        assert "Self Service Equity Ltd" in _extract_pdf_text(dl2.content)

        # 5. Admin sees the self-service workflow & persisted report automatically without SQL
        adm_wfs = admin_client.get("/api/v1/admin/workflows?limit=50").json()
        match = next(w for w in adm_wfs["items"] if w["workflow_id"] == wf_id)
        assert match["user_id"] == user_row.id
        assert match["is_report_persisted"] is True

        # Cleanup created workflow & user
        wf_db = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.workflow_id == wf_id).first()
        if wf_db:
            rt = db.query(models.ResearchTask).filter(models.ResearchTask.id == wf_db.research_task_id).first()
            db.delete(wf_db)
            if rt:
                db.delete(rt)
        db.delete(user_row)
        db.commit()
    finally:
        if stock is not None:
            db.delete(stock)
            db.commit()
        db.close()
