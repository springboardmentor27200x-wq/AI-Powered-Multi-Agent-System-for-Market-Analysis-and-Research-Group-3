"""Final Sprint Phase 4 tests: Admin Analytics, Governance/Quotas, PII Redaction, Fast Paths & 3C Corrections."""

import datetime
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.auth_service import auth_service
from backend.app.services.gemini_service import gemini_service
from backend.app.services.market_intelligence import get_market_movers
from backend.app.services.provider_governance import gemini_quota_manager, scrub_sensitive_text
from backend.app.services.stock_comparison import _compute_normalized_and_drawdown


def _create_user_and_login(client: TestClient, email: str, name: str, role: str = "USER", password: str = "StrongPass!2026") -> str:
    with SessionLocal() as db:
        user = db.query(models.User).filter(models.User.email == email).first()
        if not user:
            user = auth_service.register_user(db, full_name=name, email=email, password=password)
        user.role = role
        db.commit()
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client.cookies.get("equitylens_csrf") or ""


def test_admin_analytics_rbac_privacy_windows_and_validation_telemetry(monkeypatch):
    assistant_rate_limiter.reset()
    gemini_quota_manager.reset()

    anon = TestClient(app, headers={"Origin": "http://testserver"})
    for ep in (
        "/api/v1/admin/analytics/overview",
        "/api/v1/admin/analytics/agents",
        "/api/v1/admin/analytics/copilot",
        "/api/v1/admin/analytics/governance",
        "/api/v1/admin/analytics/evaluation",
    ):
        assert anon.get(ep).status_code == 401

    user_client = TestClient(app, headers={"Origin": "http://testserver"})
    csrf_u = _create_user_and_login(user_client, "p4_normal@example.com", "Phase4 User", role="USER")
    for ep in (
        "/api/v1/admin/analytics/overview",
        "/api/v1/admin/analytics/agents",
        "/api/v1/admin/analytics/copilot",
        "/api/v1/admin/analytics/governance",
        "/api/v1/admin/analytics/evaluation",
    ):
        assert user_client.get(ep).status_code == 403

    admin_client = TestClient(app, headers={"Origin": "http://testserver"})
    _create_user_and_login(admin_client, "p4_admin@example.com", "Phase4 Admin", role="ADMIN")

    # Create a private Copilot message + idempotent duplicate test under user account
    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert rel
        rel_id = rel.id

    conv = user_client.post(
        "/api/v1/assistant/conversations",
        json={"context": {"stock_id": rel_id, "page_id": "overview"}},
        headers={"X-CSRF-Token": csrf_u},
    ).json()
    uid = conv["conversation_uid"]

    secret_phrase = "CONFIDENTIAL_USER_PORTFOLIO_XYZ_9912"
    # Fast-path deterministic query must NOT call Gemini and must return explicit 0 tokens + stage timings
    monkeypatch.setattr(
        gemini_service,
        "call_structured_interpretation",
        lambda **kw: (_ for _ in ()).throw(AssertionError("Fast-path query should skip Gemini")),
    )
    msg_resp = user_client.post(
        f"/api/v1/assistant/conversations/{uid}/messages",
        json={
            "message": f"What is ROE? {secret_phrase}",
            "context": {"stock_id": rel_id, "page_id": "overview"},
            "idempotency_key": "p4-fastpath-1",
        },
        headers={"X-CSRF-Token": csrf_u},
    )
    assert msg_resp.status_code == 200
    rbody = msg_resp.json()["response"]
    assert rbody["fast_path_used"] is True
    assert rbody["token_usage"] == {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    assert isinstance(rbody.get("timing_breakdown"), dict)
    assert rbody["timing_breakdown"]["gemini_ms"] == 0

    # Admin analytics endpoints succeed & NEVER expose private prompt content
    ov = admin_client.get("/api/v1/admin/analytics/overview", params={"window": "today"})
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["timezone"] == "Asia/Kolkata"
    assert "lifetime_platform_state" in ov_data and "window_activity" in ov_data
    assert ov_data["window_activity"]["copilot_unique_requests"] >= 1

    # Invalid window returns 422
    assert admin_client.get("/api/v1/admin/analytics/overview", params={"window": "invalid"}).status_code == 422

    cop = admin_client.get("/api/v1/admin/analytics/copilot", params={"window": "today"})
    assert cop.status_code == 200
    assert secret_phrase not in cop.text
    cop_data = cop.json()
    assert cop_data["fast_path_turns"] >= 1
    assert cop_data["unique_logical_requests"] >= 1

    ag = admin_client.get("/api/v1/admin/analytics/agents", params={"window": "all"})
    assert ag.status_code == 200
    assert len(ag.json()["specialist_analytics"]) == 4

    gov = admin_client.get("/api/v1/admin/analytics/governance")
    assert gov.status_code == 200
    gov_data = gov.json()
    assert "licensing_inventory" in gov_data and len(gov_data["licensing_inventory"]) == 4
    assert "isolation_invariants" in {c["check_id"] for c in gov_data["integrity_checks"]["checks"]}
    assert settings.GEMINI_API_KEY not in gov.text or not settings.GEMINI_API_KEY


def test_governance_quotas_provider_toggles_pii_and_registration_gate(monkeypatch):
    gemini_quota_manager.reset()
    try:
        # 1. PII scrubbing preserves numbers while stripping secrets/emails/PAN
        cleaned, cats = scrub_sensitive_text("Email john@corp.in PAN ABCDE1234F AIzaSyFakeKey123456789012345 ROE=18.5%")
        assert "john@corp.in" not in cleaned
        assert "ABCDE1234F" not in cleaned
        assert "AIzaSyFakeKey" not in cleaned
        assert "18.5%" in cleaned
        assert "EMAIL" in cats and "PAN_ID" in cats

        # 2. Gemini RPM budget exhaustion forces clean deterministic fallback
        monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
        monkeypatch.setattr(settings, "GEMINI_RPM_LIMIT", 1)
        ok1, _ = gemini_quota_manager.check_and_reserve()
        ok2, reason2 = gemini_quota_manager.check_and_reserve()
        assert ok1 is True
        assert ok2 is False
        assert "QUOTA_RPM_EXCEEDED" in (reason2 or "")

        # 3. GEMINI_ENABLED=false short-circuits cleanly without error
        monkeypatch.setattr(settings, "GEMINI_ENABLED", False)
        res_dis = gemini_service.generate_json_interpretation(
            prompt="Test",
            system_instruction="Test",
            fallback_data={"summary": "Deterministic only"},
        )
        assert res_dis["ai_available"] is False
        assert res_dis["model_name"] == "None"
        assert "disabled" in (res_dis.get("fallback_reason") or "").lower()

        # 4. Restricted Academic Demo Mode / PUBLIC_REGISTRATION_ENABLED=false blocks /register
        client = TestClient(app, headers={"Origin": "http://testserver"})
        monkeypatch.setattr(settings, "PUBLIC_REGISTRATION_ENABLED", False)
        pol = client.get("/api/v1/auth/access-policy")
        assert pol.status_code == 200
        assert pol.json()["public_registration_enabled"] is False
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Blocked User",
                "email": "blocked_demo@example.com",
                "password": "StrongPass!2026",
                "confirm_password": "StrongPass!2026",
                "accepted_terms": True,
            },
        )
        assert reg.status_code == 403
    finally:
        gemini_quota_manager.reset()


def test_phase3c_targeted_corrections_movers_benchmark_and_raw_close():
    now = datetime.datetime.now(datetime.timezone.utc)
    d0 = datetime.date(2026, 12, 1)
    dates = [d0 + datetime.timedelta(days=i) for i in range(7)]

    # Section 14.3 + 14.4: RAW_CLOSE caution + benchmark omitting first and last day -> ALL series & returns align strictly!
    class _Bar:
        def __init__(self, dt, close, adj):
            self.date = dt
            self.close = close
            self.adj_close = adj

    # Common equity dates = dates[0..6] (0 -> 6); benchmark only has dates[1..5] (5 sessions)
    prices_a = [_Bar(d, 100.0 + i * 10.0, None) for i, d in enumerate(dates)]
    prices_b = [_Bar(d, 200.0 + i * 5.0, 200.0 + i * 5.0) for i, d in enumerate(dates)]
    prices_bench = [_Bar(d, 1000.0 + idx * 20.0, 1000.0 + idx * 20.0) for idx, d in enumerate(dates[1:6])]

    out = _compute_normalized_and_drawdown(prices_a, prices_b, prices_bench, period="1mo")
    assert out["price_basis"] == "RAW_CLOSE"
    assert out["raw_close_caution"] is True
    assert "PROVISIONAL BASIS NOTICE" in out["basis_disclosure"]
    assert out["start_date"] == dates[1].isoformat()
    assert out["end_date"] == dates[5].isoformat()
    assert out["benchmark"]["start_date"] == dates[1].isoformat()
    assert out["benchmark"]["end_date"] == dates[5].isoformat()
    # A went 110 -> 150 (+36.36%), B went 205 -> 225 (+9.76%), Bench went 1000 -> 1080 (+8.00%)
    assert out["performance_summary"]["company_a_return_pct"] == out["benchmark"]["company_a_period_return_pct"]
    assert out["performance_summary"]["company_b_return_pct"] == out["benchmark"]["company_b_period_return_pct"]

    # Section 14.1 + 14.2: Non-NIFTY tickers & mismatched latest date excluded cleanly in movers
    with SessionLocal() as db:
        stale_stock = models.Stock(ticker="STALE_MOV_TEST", name="Stale Co", exchange="NSE", instrument_type="EQUITY", provider_symbol="STALE.NS")
        db.add(stale_stock)
        db.flush()
        db.add_all([
            models.MarketPrice(stock_id=stale_stock.id, date=datetime.date(2025, 1, 1), open=10, high=10, low=10, close=10, adj_close=10, volume=100, source="yfinance", retrieved_at=now),
            models.MarketPrice(stock_id=stale_stock.id, date=datetime.date(2025, 1, 2), open=12, high=12, low=12, close=12, adj_close=12, volume=100, source="yfinance", retrieved_at=now),
        ])
        db.commit()
        try:
            mov = get_market_movers(db)
            assert mov["universe_label"] == "Tracked Companies"
            assert mov["is_complete_market_coverage"] is False
            assert all(x["ticker"] != "STALE_MOV_TEST" for x in mov["gainers"] + mov["losers"] + mov["most_active"])
        finally:
            db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == stale_stock.id).delete(synchronize_session=False)
            db.delete(stale_stock)
            db.commit()
