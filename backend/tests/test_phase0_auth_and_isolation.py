"""Phase 0 Verification Tests: Auth, Security, RBAC, User Isolation, Demo Requests & Admin Monitoring."""

import datetime
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db import models
from backend.app.services.gemini_service import gemini_service


def test_registration_persistence_and_security_controls():
    client = TestClient(app, headers={"Origin": "http://testserver"})

    # Weak password rejected
    weak_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Weak Pass User",
            "email": "weak@test.local",
            "password": "password123",
            "confirm_password": "password123",
            "accepted_terms": True
        }
    )
    assert weak_res.status_code == 400

    # Valid registration with long passphrase
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Priya Nair",
            "email": "  PRIYA.NAIR@Test.Local ",
            "password": "Correct Horse Battery Staple 2026",
            "confirm_password": "Correct Horse Battery Staple 2026",
            "organization": "Deccan Capital",
            "professional_role": "Research Analyst",
            "accepted_terms": True
        }
    )
    assert reg_res.status_code == 201
    user_json = reg_res.json()["user"]
    assert user_json["email"] == "priya.nair@test.local"
    assert user_json["role"] == "USER"
    assert "password_hash" not in user_json

    # Verify DB persistence & Argon2id hash
    db = SessionLocal()
    try:
        u = db.query(models.User).filter(models.User.email == "priya.nair@test.local").first()
        assert u is not None
        assert u.password_hash.startswith("$argon2id$")
        assert u.role == "USER"
    finally:
        db.close()

    # Duplicate email handled safely
    dup_res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Duplicate User",
            "email": "priya.nair@test.local",
            "password": "AnotherStrongPassphrase2026",
            "confirm_password": "AnotherStrongPassphrase2026",
            "accepted_terms": True
        }
    )
    assert dup_res.status_code == 409


def test_login_session_csrf_logout_and_rate_limiting():
    client = TestClient(app, headers={"Origin": "http://testserver"})

    # Bad login returns generic 401
    bad_res = client.post(
        "/api/v1/auth/login",
        json={"email": "nonexistent@test.local", "password": "wrong"}
    )
    assert bad_res.status_code == 401
    assert bad_res.json()["detail"] == "Invalid email or password."

    # Valid login sets HttpOnly session + CSRF cookies
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "priya.nair@test.local", "password": "Correct Horse Battery Staple 2026"}
    )
    assert login_res.status_code == 200
    csrf_token = login_res.json()["csrf_token"]
    assert csrf_token

    # Accessing protected route works with cookie
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "priya.nair@test.local"

    # Mutating route without CSRF fails with 403
    csrf_fail = client.post("/api/v1/stocks/select?ticker=RELIANCE&exchange=NSE")
    assert csrf_fail.status_code == 403

    # Untrusted Origin rejected with 403
    origin_fail = client.post(
        "/api/v1/stocks/select?ticker=RELIANCE&exchange=NSE",
        headers={"X-CSRF-Token": csrf_token, "Origin": "https://evil.example"}
    )
    assert origin_fail.status_code == 403

    # Logout with valid CSRF revokes session
    logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert logout_res.status_code == 200

    # Session rejected after logout
    after_logout = client.get("/api/v1/auth/me")
    assert after_logout.status_code == 401


def test_login_rate_limiting_per_account_and_per_client():
    client = TestClient(app, headers={"Origin": "http://testserver"})

    # Exhaust per-account limit (5 attempts)
    for _ in range(5):
        r = client.post("/api/v1/auth/login", json={"email": "analyst@test.local", "password": "wrong"})
        assert r.status_code == 401

    limited = client.post("/api/v1/auth/login", json={"email": "analyst@test.local", "password": "wrong"})
    assert limited.status_code == 429

    # Also test per-client limit across distinct rotating emails (max_ip = 15)
    for i in range(10):
        client.post("/api/v1/auth/login", json={"email": f"spray_{i}@test.local", "password": "wrong"})
    ip_limited = client.post("/api/v1/auth/login", json={"email": "fresh_target@test.local", "password": "wrong"})
    assert ip_limited.status_code == 429


def test_multi_user_isolation_and_anonymous_record_protection(monkeypatch):
    # Prevent live Gemini calls during isolation test
    from backend.app.core.config import settings
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(gemini_service, "_client", None)
    monkeypatch.setattr(gemini_service, "api_key", "")

    user_a = TestClient(app, headers={"Origin": "http://testserver"})
    user_b = TestClient(app, headers={"Origin": "http://testserver"})

    # Register User A & User B
    for idx, c in enumerate([user_a, user_b], start=1):
        email = f"isolated_{idx}@test.local"
        pw = f"UniquePassphrase_{idx}_2026"
        reg = c.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"Isolated User {idx}",
                "email": email,
                "password": pw,
                "confirm_password": pw,
                "accepted_terms": True
            }
        )
        assert reg.status_code == 201
        lgn = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
        assert lgn.status_code == 200
        c.headers.update({"X-CSRF-Token": lgn.json()["csrf_token"]})

    # Seed an anonymous legacy research task (user_id=NULL)
    db = SessionLocal()
    try:
        reliance = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        reliance_id = reliance.id
        now = datetime.datetime.now(datetime.timezone.utc)
        anon_task = models.ResearchTask(
            stock_id=reliance.id,
            user_id=None,
            session_id="legacy-anon",
            requested_agents="FUNDAMENTAL",
            status="COMPLETED",
            created_at=now,
            started_at=now,
            completed_at=now
        )
        db.add(anon_task)
        db.commit()
        db.refresh(anon_task)
        anon_res = models.AgentResult(
            research_task_id=anon_task.id,
            stock_id=reliance.id,
            agent_name="FUNDAMENTAL",
            status="COMPLETED",
            analysis_output={"legacy": True},
            ai_available=False,
            created_at=now,
            completed_at=now
        )
        db.add(anon_res)
        db.commit()
        db.refresh(anon_res)
        anon_result_id = anon_res.id
    finally:
        db.close()

    # User A searches and selects RELIANCE; User B searches and selects TCS
    sa = user_a.get("/api/v1/stocks/search?q=RELIANCE")
    assert sa.status_code == 200
    sel_a = user_a.post(f"/api/v1/stocks/select?ticker=RELIANCE&exchange=NSE&history_id={sa.json()['history_id']}")
    assert sel_a.status_code == 200

    sb = user_b.get("/api/v1/stocks/search?q=TCS")
    assert sb.status_code == 200
    sel_b = user_b.post(f"/api/v1/stocks/select?ticker=TCS&exchange=NSE&history_id={sb.json()['history_id']}")
    assert sel_b.status_code == 200

    # Verify independent selections persisted per user
    me_a = user_a.get("/api/v1/auth/me").json()
    me_b = user_b.get("/api/v1/auth/me").json()
    assert me_a["last_selected_stock"]["ticker"] == "RELIANCE"
    assert me_b["last_selected_stock"]["ticker"] == "TCS"

    # User A runs Fundamental Agent
    run_a = user_a.get(f"/api/v1/agents/fundamental/{reliance_id}")
    assert run_a.status_code == 200

    hist_a = user_a.get("/api/v1/agents/history").json()
    hist_b = user_b.get("/api/v1/agents/history").json()
    assert hist_a["total_count"] == 1
    assert hist_b["total_count"] == 0  # User B sees neither User A's nor anonymous records!

    result_a_id = hist_a["items"][0]["id"]

    # User B cannot open User A's research result or legacy anonymous result
    assert user_b.get(f"/api/v1/agents/history/{result_a_id}").status_code == 403
    assert user_b.get(f"/api/v1/agents/history/{anon_result_id}").status_code == 403


def test_demo_request_submission_and_admin_dashboard(auth_client, admin_client):
    anon = TestClient(app, headers={"Origin": "http://testserver"})

    demo_res = anon.post(
        "/api/v1/demo-requests",
        json={
            "full_name": "Vikram Mehta",
            "email": "vikram@institutional.in",
            "organization": "Mehta Asset Management",
            "professional_role": "Chief Investment Officer",
            "preferred_datetime": "2026-12-10T11:00",
            "timezone": "IST (Asia/Kolkata, UTC+05:30)",
            "requirements": "Team rollout for 10 equity analysts."
        }
    )
    assert demo_res.status_code == 201
    assert demo_res.json()["message"] == "Your demo request has been submitted."
    req_id = demo_res.json()["request_id"]

    # Normal user blocked from admin endpoints
    assert auth_client.get("/api/v1/admin/overview").status_code == 403
    assert auth_client.get("/api/v1/admin/demo-requests").status_code == 403

    # Admin retrieves real DB overview & manages demo request
    ov = admin_client.get("/api/v1/admin/overview")
    assert ov.status_code == 200
    ov_data = ov.json()
    assert ov_data["database"]["connected"] is True
    assert ov_data["counts"]["pending_demo_requests"] >= 1
    assert ov_data["counts"]["registered_users"] >= 2

    # Admin users endpoint never leaks password_hash
    users_res = admin_client.get("/api/v1/admin/users").json()
    for u in users_res["items"]:
        assert "password_hash" not in u

    # Admin updates demo status
    patch_res = admin_client.patch(f"/api/v1/admin/demo-requests/{req_id}", json={"status": "CONFIRMED"})
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "CONFIRMED"
