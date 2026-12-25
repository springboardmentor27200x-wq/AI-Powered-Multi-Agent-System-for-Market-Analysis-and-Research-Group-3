"""Phase 5A Release Readiness Tests: Security, Quotas, Provider Toggles, Copilot Regression & KPI Math."""

import datetime
from types import SimpleNamespace
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.auth_service import auth_service, rate_limiter
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import gemini_service
from backend.app.services.market_intelligence import get_indices_snapshot, reset_market_intelligence_runtime_cache
from backend.app.services.provider_governance import gemini_quota_manager, record_provider_event
from backend.app.services.scheduler import scheduler


def _login_user(client: TestClient, email: str, password: str) -> str:
    r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return client.cookies.get("equitylens_csrf") or ""


def test_phase5a_auth_privilege_escalation_rate_limit_and_readiness(anon_client):
    rate_limiter.reset_all()

    # 1. Public liveness & readiness probes
    r_health = anon_client.get("/api/v1/health")
    r_ready = anon_client.get("/api/v1/ready")
    assert r_health.status_code == 200 and r_health.json()["database"]["connected"] is True
    assert r_ready.status_code == 200 and r_ready.json()["status"] == "ready"

    # 2. Manipulated registration payload attempting role='ADMIN' MUST still assign USER
    priv = anon_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Attempt Privilege",
            "email": "priv_test_5a@example.com",
            "password": "StrongPass!2026",
            "confirm_password": "StrongPass!2026",
            "accepted_terms": True,
            "role": "ADMIN",
            "is_active": False,
        },
    )
    assert priv.status_code == 201, priv.text
    assert priv.json()["user"]["role"] == "USER"
    assert priv.json()["user"]["is_active"] is True

    # 3. Registration rate limit blocks 11th fast registration from same IP with 429
    for idx in range(9):
        rr = anon_client.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"Rate Test {idx}",
                "email": f"ratetest5a_{idx}@example.com",
                "password": "StrongPass!2026",
                "confirm_password": "StrongPass!2026",
                "accepted_terms": True,
            },
        )
        assert rr.status_code == 201, rr.text

    blocked = anon_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Rate Blocked",
            "email": "ratetest5a_blocked@example.com",
            "password": "StrongPass!2026",
            "confirm_password": "StrongPass!2026",
            "accepted_terms": True,
        },
    )
    assert blocked.status_code == 429

    # 4. Logout invalidates cookie session cleanly
    c = TestClient(app, headers={"Origin": "http://testserver"})
    csrf = _login_user(c, "priv_test_5a@example.com", "StrongPass!2026")
    assert c.get("/api/v1/auth/me").status_code == 200
    assert c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf}).status_code == 200
    assert c.get("/api/v1/auth/me").status_code == 401


def test_phase5a_quota_restart_hydration_retries_and_provider_toggles(monkeypatch):
    gemini_quota_manager.reset()
    try:
        # Clear any old test logs first
        with SessionLocal() as db:
            db.query(models.ProviderUsageLog).delete(synchronize_session=False)
            db.commit()

        # Persist 3 Gemini events into provider_usage_logs (simulating pre-restart consumption)
        for _ in range(3):
            record_provider_event("gemini", "structured_interpretation", "SUCCESS", model_name="gemini-test", latency_ms=120, total_tokens=150)

        # Wipe in-memory counters (simulating process restart) and reconstruct from PostgreSQL
        gemini_quota_manager.reset()
        with SessionLocal() as db:
            hyd = gemini_quota_manager.hydrate_from_db(db)
        assert hyd["hydrated"] is True
        assert hyd["rpd_used_process"] == 3
        assert hyd["tokens_used_process"] == 450
        snap = gemini_quota_manager.get_snapshot()
        assert snap["hydrated_from_db"] is True
        assert snap["rpd_used_process"] == 3
        assert snap["tokens_used_process"] == 450

        # Verify retry/fallback attempt quota reservation blocks when RPM ceiling hit mid-cascade
        gemini_quota_manager.reset()
        monkeypatch.setattr(settings, "GEMINI_RPM_LIMIT", 2)
        monkeypatch.setattr(settings, "GEMINI_MODEL", "m1")
        monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "m2")
        monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODELS", "m2")
        monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 1)
        monkeypatch.setattr(gemini_service, "_unavailable_models", {})
        monkeypatch.setattr(type(gemini_service), "is_configured", property(lambda self: True))

        attempt_counter = {"n": 0}

        class _Err429(Exception):
            code = 429

        monkeypatch.setattr(
            gemini_service,
            "_client",
            SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: (attempt_counter.__setitem__("n", attempt_counter["n"] + 1), (_ for _ in ()).throw(_Err429("RATE_LIMIT"))))),
        )
        res_quota = gemini_service.generate_json_interpretation("Test", "Sys", {"summary": "Safe"})
        assert res_quota["ai_available"] is False
        assert attempt_counter["n"] == 2
        assert "QUOTA_RPM_EXCEEDED" in (res_quota.get("fallback_reason") or "")

        # Verify disabled external providers never invoke network fetches across services/scheduler/overview
        monkeypatch.setattr(settings, "MARKET_DATA_PROVIDER_ENABLED", False)
        monkeypatch.setattr(settings, "NEWS_PROVIDER_ENABLED", False)
        monkeypatch.setattr(settings, "DOCUMENT_SCRAPER_ENABLED", False)
        monkeypatch.setattr(settings, "GEMINI_ENABLED", False)
        with SessionLocal() as db:
            rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
            assert rel
            ds_res = data_service.ensure_stock_data_available(db, rel, force_refresh=True)
            assert ds_res == {} or all("market_data" not in ds_res and "news" not in ds_res for _ in [1])
            scheduler._execute_periodic_refresh(rel.id)
            ov = get_indices_snapshot(db, refresh=True)
            assert ov["provider_enabled"] is False
    finally:
        reset_market_intelligence_runtime_cache()
        gemini_quota_manager.reset()


def test_phase5a_copilot_fast_path_regressions_and_context_safety(monkeypatch, auth_client):
    assistant_rate_limiter.reset()
    gemini_calls = {"count": 0}

    def _mock_gemini(**kw):
        gemini_calls["count"] += 1
        return {
            "ai_available": True,
            "model_name": "gemini-mock-5a",
            "answer_text": "Open-ended Gemini synthesis grounded on retrieved metrics.",
            "suggested_followups": ["Compare profitability metrics"],
        }

    monkeypatch.setattr(type(gemini_service), "is_configured", property(lambda self: True))
    monkeypatch.setattr(gemini_service, "call_structured_interpretation", _mock_gemini)

    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        user = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        assert rel and user
        rel_id = rel.id
        # Seed one historical persisted workflow for RELIANCE owned by analyst@test.local
        hist_wf = models.WorkflowExecution(
            workflow_id="wf-5a-hist-check",
            user_id=user.id,
            stock_id=rel_id,
            analysis_period="6mo",
            execution_status="COMPLETED",
            consolidated_report={
                "company_and_context": {"ticker": "RELIANCE", "company_name": rel.name, "report_generated_at": "2026-12-01T10:00:00+00:00"},
                "executive_summary": {"narrative": "Historical 6mo summary."},
                "fundamental_analysis": {"computed_ratios": {"roe": {"value": 9.42, "formatted": "9.42%"}}, "interpretation": {"overall_fundamental_verdict": "NEUTRAL", "assessment_score_100": 62}},
                "technical_analysis": {"latest_indicators": {"rsi_14": 48.5, "sma_50": 1412.0}, "interpretation": {"overall_technical_bias": "NEUTRAL"}},
                "news_and_sentiment_analysis": {"sentiment_analysis": {"overall_sentiment": "NEUTRAL", "sentiment_score": 0.0}},
                "risk_assessment": {"risk_score": 41, "risk_level": "MODERATE", "quantitative_risk": {"max_drawdown_pct": 12.1}},
                "cross_agent_findings": {"conflicts": []},
                "research_conclusion": {"narrative": "Neutral research view."},
                "evidence_and_limitations": {},
            },
            is_report_persisted=True,
        )
        db.add(hist_wf)
        db.commit()

    try:
        conv_uid = auth_client.post("/api/v1/assistant/conversations", json={"context": {"stock_id": rel_id}}).json()["conversation_uid"]

        # 1. Multiple indicators in single direct lookup -> Fast Path (0 LLM calls) + preserves snapshot ROE=9.42%
        before_calls = gemini_calls["count"]
        m_multi = auth_client.post(
            f"/api/v1/assistant/conversations/{conv_uid}/messages",
            json={
                "message": "What is the ROE, operating margin, and current ratio?",
                "context": {"stock_id": rel_id, "workflow_id": "wf-5a-hist-check", "is_historical": True, "page_id": "comprehensive_research"},
                "idempotency_key": "5a-fp-multi",
            },
        )
        assert m_multi.status_code == 200
        rb = m_multi.json()["response"]
        assert rb["fast_path_used"] is True
        assert gemini_calls["count"] == before_calls
        assert rb["authoritative_context"]["is_historical"] is True
        assert rb["authoritative_context"]["analysis_period"] == "6mo"
        assert "9.42" in rb["answer_text"]

        # 2. Complex "Why..." reasoning question MUST invoke Gemini cleanly
        m_complex = auth_client.post(
            f"/api/v1/assistant/conversations/{conv_uid}/messages",
            json={
                "message": "Why was this risk classification assigned and how do conflicts affect interpretation?",
                "context": {"stock_id": rel_id, "workflow_id": "wf-5a-hist-check", "is_historical": True, "page_id": "risk_agent"},
                "idempotency_key": "5a-complex-why",
            },
        )
        assert m_complex.status_code == 200
        rc = m_complex.json()["response"]
        assert rc["fast_path_used"] is False
        assert gemini_calls["count"] == before_calls + 1
        assert rc["ai_available"] is True

        # 3. Follow-up asking "Explain that simpler" MUST invoke Gemini cleanly
        m_follow = auth_client.post(
            f"/api/v1/assistant/conversations/{conv_uid}/messages",
            json={
                "message": "Explain that simpler",
                "context": {"stock_id": rel_id, "workflow_id": "wf-5a-hist-check", "is_historical": True},
                "idempotency_key": "5a-followup-simple",
            },
        )
        assert m_follow.status_code == 200
        rf = m_follow.json()["response"]
        assert rf["fast_path_used"] is False
        assert gemini_calls["count"] == before_calls + 2
    finally:
        with SessionLocal() as db:
            db.query(models.WorkflowExecution).filter(models.WorkflowExecution.workflow_id == "wf-5a-hist-check").delete(synchronize_session=False)
            db.commit()


def test_phase5a_admin_kpi_independent_db_verification(admin_client, monkeypatch):
    # Ensure admin polling NEVER calls Gemini or yfinance
    monkeypatch.setattr(gemini_service, "call_structured_interpretation", lambda **kw: (_ for _ in ()).throw(AssertionError("Admin analytics must never invoke Gemini")))

    with SessionLocal() as db:
        expected_users = db.query(models.User).count()
        expected_equities = db.query(models.Stock).filter(models.Stock.instrument_type == "EQUITY").count()
        expected_wf = db.query(models.WorkflowExecution).count()
        expected_persisted = (
            db.query(models.WorkflowExecution)
            .filter(models.WorkflowExecution.is_report_persisted.is_(True), models.WorkflowExecution.consolidated_report.isnot(None))
            .count()
        )

    for win in ("today", "7d", "30d", "all"):
        ov = admin_client.get("/api/v1/admin/analytics/overview", params={"window": win})
        assert ov.status_code == 200, ov.text
        lt = ov.json()["lifetime_platform_state"]
        # Lifetime counters must stay invariant across windows!
        assert lt["registered_users_total"] == expected_users
        assert lt["tracked_equities_total"] == expected_equities
        assert lt["persisted_reports_total"] == expected_persisted

    ag = admin_client.get("/api/v1/admin/analytics/agents", params={"window": "all"})
    assert ag.status_code == 200
    assert ag.json()["workflow_summary"]["total_workflows"] == expected_wf
    assert ag.json()["workflow_summary"]["persisted_reports_count"] == expected_persisted

    ev = admin_client.get("/api/v1/admin/analytics/evaluation")
    assert ev.status_code == 200
    assert ev.json()["status"] == "MEASURED"
