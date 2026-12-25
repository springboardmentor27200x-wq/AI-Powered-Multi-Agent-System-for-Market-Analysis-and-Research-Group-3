"""Phase 5A.4B Wave 1 Tests: Secure Password Recovery, Change Password, Origin/CSRF, Headers, Sanitization & DB Health."""

from concurrent.futures import ThreadPoolExecutor
import datetime
from types import SimpleNamespace
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from backend.app.core.config import Settings, settings, validate_production_security
from backend.app.db import models
from backend.app.db.session import SessionLocal, engine
from backend.app.main import app
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.auth_service import SlidingWindowRateLimiter, auth_service, rate_limiter
from backend.app.services.db_health_service import run_automated_integrity_checks
from backend.app.services.email_service import (
    EmailDispatchResult,
    email_service,
    password_recovery_dispatcher,
    test_email_outbox,
)


def _origin_client() -> TestClient:
    return TestClient(app, headers={"Origin": "http://testserver"})


def _create_user_and_login(email: str, password: str = "InitialPassphrase2026!", *, is_active: bool = True):
    c = _origin_client()
    db = SessionLocal()
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        u = models.User(
            full_name="Wave1 Test User",
            email=email.strip().lower(),
            password_hash=auth_service.hash_password(password),
            organization="EquityLens QA",
            professional_role="Analyst",
            role="USER",
            is_active=is_active,
            created_at=now,
            updated_at=now,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        uid = u.id
    finally:
        db.close()

    if is_active:
        res = c.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert res.status_code == 200, res.text
        c.headers.update({"X-CSRF-Token": res.json()["csrf_token"]})
    return c, uid


def _extract_fragment_token(text_body: str) -> str:
    marker = "/reset-password#token="
    idx = text_body.find(marker)
    assert idx != -1, f"Reset URL fragment missing in email body: {text_body}"
    rest = text_body[idx + len(marker):]
    return rest.splitlines()[0].strip()


def test_5a4b_forgot_password_parity_hashing_superseded_and_concurrent_issuance(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    monkeypatch.setattr(settings, "PASSWORD_RESET_ENABLED", True)
    test_email_outbox.clear()

    active_email = f"w1_active_{uuid.uuid4().hex[:6]}@test.local"
    inactive_email = f"w1_inactive_{uuid.uuid4().hex[:6]}@test.local"
    missing_email = f"w1_missing_{uuid.uuid4().hex[:6]}@test.local"

    _, active_id = _create_user_and_login(active_email, is_active=True)
    _, inactive_id = _create_user_and_login(inactive_email, is_active=False)

    anon = _origin_client()
    r1 = anon.post("/api/v1/auth/forgot-password", json={"email": f"  {active_email.upper()}  "})
    r2 = anon.post("/api/v1/auth/forgot-password", json={"email": inactive_email})
    r3 = anon.post("/api/v1/auth/forgot-password", json={"email": missing_email})
    assert password_recovery_dispatcher.wait_for_idle(5.0)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r3.status_code == 200
    assert r1.json() == r2.json() == r3.json()
    assert "token" not in r1.json()
    assert "no-store" in r1.headers.get("cache-control", "").lower()
    assert r1.headers.get("referrer-policy") == "no-referrer"

    msgs = test_email_outbox.get_messages()
    assert len(msgs) == 1
    assert msgs[0]["to_email"] == active_email
    raw_token_1 = _extract_fragment_token(msgs[0]["text_body"])
    assert len(raw_token_1) >= 32

    with SessionLocal() as db:
        assert db.query(models.PasswordResetToken).filter(models.PasswordResetToken.user_id == inactive_id).count() == 0
        row1 = db.query(models.PasswordResetToken).filter(models.PasswordResetToken.user_id == active_id).one()
        assert row1.token_hash != raw_token_1
        assert row1.token_hash == auth_service.hash_token(raw_token_1)
        ttl_mins = (row1.expires_at - row1.created_at).total_seconds() / 60.0
        assert 14.5 <= ttl_mins <= 15.5
        assert row1.used_at is None
        assert row1.revoked_at is None

    # Issuing a second token revokes the first token immediately
    r_second = anon.post("/api/v1/auth/forgot-password", json={"email": active_email})
    assert r_second.status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    msgs = test_email_outbox.get_messages()
    assert len(msgs) == 2
    raw_token_2 = _extract_fragment_token(msgs[1]["text_body"])
    assert raw_token_2 != raw_token_1

    with SessionLocal() as db:
        t1_db = db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.token_hash == auth_service.hash_token(raw_token_1)
        ).one()
        t2_db = db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.token_hash == auth_service.hash_token(raw_token_2)
        ).one()
        assert t1_db.revoked_at is not None
        assert t2_db.revoked_at is None

    # Superseded token 1 must fail cleanly on reset
    sup_res = anon.post(
        "/api/v1/auth/reset-password",
        json={
            "token": raw_token_1,
            "new_password": "BrandNewPassphrase2026!",
            "confirm_password": "BrandNewPassphrase2026!",
        },
    )
    assert sup_res.status_code == 400

    # Concurrent issuance for same user leaves at most one active non-revoked token
    rate_limiter.reset_all()
    test_email_outbox.clear()
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [pool.submit(auth_service.issue_password_reset_token, SessionLocal(), active_email) for _ in range(3)]
        results = [f.result() for f in futs]
    assert all(res is not None for res in results)
    with SessionLocal() as db:
        active_rows = (
            db.query(models.PasswordResetToken)
            .filter(
                models.PasswordResetToken.user_id == active_id,
                models.PasswordResetToken.used_at.is_(None),
                models.PasswordResetToken.revoked_at.is_(None),
            )
            .all()
        )
        assert len(active_rows) == 1


def test_5a4b_reset_password_lifecycle_validation_and_session_revocation(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    monkeypatch.setattr(settings, "PASSWORD_RESET_ENABLED", True)
    test_email_outbox.clear()

    email = f"w1_reset_{uuid.uuid4().hex[:6]}@test.local"
    orig_pwd = "OriginalResetPass2026!"
    client_sess1, uid = _create_user_and_login(email, orig_pwd)

    # Open second active session + trigger failed-login lockout to verify reset clears lockout
    client_sess2 = _origin_client()
    l2 = client_sess2.post("/api/v1/auth/login", json={"email": email, "password": orig_pwd})
    assert l2.status_code == 200
    for _ in range(settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS):
        _origin_client().post("/api/v1/auth/login", json={"email": email, "password": "wrong-password"})
    assert _origin_client().post("/api/v1/auth/login", json={"email": email, "password": orig_pwd}).status_code == 429

    anon = _origin_client()
    assert anon.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    token = _extract_fragment_token(test_email_outbox.get_messages()[-1]["text_body"])

    # Invalid token fails
    assert anon.post(
        "/api/v1/auth/reset-password",
        json={"token": "Z" * 32, "new_password": "ValidNewPassword2026!", "confirm_password": "ValidNewPassword2026!"},
    ).status_code == 400

    # Password mismatch fails without consuming token
    assert anon.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "ValidNewPassword2026!", "confirm_password": "DifferentPassword2026!"},
    ).status_code == 400

    # Weak password fails without consuming token
    assert anon.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "password123", "confirm_password": "password123"},
    ).status_code == 400

    # Current password reuse blocked without consuming token
    reuse_res = anon.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": orig_pwd, "confirm_password": orig_pwd},
    )
    assert reuse_res.status_code == 400
    assert "differ" in reuse_res.json()["detail"].lower()

    # Valid reset completes, updates hash, revokes ALL active sessions, clears account lockout
    new_pwd = "RotatedStrongPassphrase2026!"
    ok_res = anon.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": new_pwd, "confirm_password": new_pwd},
    )
    assert ok_res.status_code == 200
    assert "no-store" in ok_res.headers.get("cache-control", "").lower()

    # Existing sessions 1 & 2 immediately rejected
    assert client_sess1.get("/api/v1/auth/me").status_code == 401
    assert client_sess2.get("/api/v1/auth/me").status_code == 401

    # Consumed token replay rejected
    replay_res = anon.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "AnotherPassword2026!", "confirm_password": "AnotherPassword2026!"},
    )
    assert replay_res.status_code == 400

    # Old password rejected, new password succeeds cleanly
    assert _origin_client().post("/api/v1/auth/login", json={"email": email, "password": orig_pwd}).status_code == 401
    new_login = _origin_client().post("/api/v1/auth/login", json={"email": email, "password": new_pwd})
    assert new_login.status_code == 200

    # Expired token fails cleanly
    with SessionLocal() as db:
        exp_raw = auth_service.generate_opaque_token()
        now = datetime.datetime.now(datetime.timezone.utc)
        db.add(models.PasswordResetToken(
            user_id=uid,
            token_hash=auth_service.hash_token(exp_raw),
            created_at=now - datetime.timedelta(minutes=20),
            expires_at=now - datetime.timedelta(minutes=5),
        ))
        db.commit()
    assert anon.post(
        "/api/v1/auth/reset-password",
        json={"token": exp_raw, "new_password": "FreshPassphrase2026!", "confirm_password": "FreshPassphrase2026!"},
    ).status_code == 400


def test_5a4b_postgresql_concurrent_token_consumption_and_concurrent_login(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    test_email_outbox.clear()

    email = f"w1_conc_{uuid.uuid4().hex[:6]}@test.local"
    orig_pwd = "ConcStartPass2026!"
    _, uid = _create_user_and_login(email, orig_pwd)

    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    token = _extract_fragment_token(test_email_outbox.get_messages()[-1]["text_body"])

    # 4 concurrent reset submissions using exact same single-use token -> strictly 1 succeeds
    def _try_reset(idx: int):
        c = _origin_client()
        return c.post(
            "/api/v1/auth/reset-password",
            json={
                "token": token,
                "new_password": f"ConcurrentWinner{idx}2026!",
                "confirm_password": f"ConcurrentWinner{idx}2026!",
            },
        ).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(_try_reset, range(4)))
    assert statuses.count(200) == 1
    assert statuses.count(400) == 3

    # Concurrent login with superseded password racing against reset cannot leave an active session
    rate_limiter.reset_all()
    race_email = f"w1_race_{uuid.uuid4().hex[:6]}@test.local"
    race_old = "RaceOriginalPass2026!"
    race_new = "RaceRotatedPass2026!"
    _, race_uid = _create_user_and_login(race_email, race_old)
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": race_email}).status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    race_tok = _extract_fragment_token(test_email_outbox.get_messages()[-1]["text_body"])

    def _race_login():
        c = _origin_client()
        r = c.post("/api/v1/auth/login", json={"email": race_email, "password": race_old})
        return r.status_code, c

    def _race_reset():
        r = _origin_client().post(
            "/api/v1/auth/reset-password",
            json={"token": race_tok, "new_password": race_new, "confirm_password": race_new},
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_lgn = pool.submit(_race_login)
        f_rst = pool.submit(_race_reset)
        lgn_status, lgn_client = f_lgn.result()
        rst_status = f_rst.result()

    assert rst_status == 200
    assert lgn_status in (200, 401)
    # Regardless of thread execution order, after both commit either 0 sessions exist or /me is 401
    assert lgn_client.get("/api/v1/auth/me").status_code == 401
    with SessionLocal() as db:
        active_sessions = (
            db.query(models.UserSession)
            .filter(models.UserSession.user_id == race_uid, models.UserSession.revoked_at.is_(None))
            .count()
        )
        assert active_sessions == 0


def test_5a4b_rate_limits_email_failure_disabled_mode_and_host_header_poisoning(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    monkeypatch.setattr(settings, "FRONTEND_BASE_URL", "http://localhost:5173")
    test_email_outbox.clear()

    email = f"w1_rl_{uuid.uuid4().hex[:6]}@test.local"
    _, uid = _create_user_and_login(email, "RateLimitPass2026!")

    # Host header poisoning attempt must NOT affect email reset URL
    poison_client = TestClient(app, headers={"Origin": "http://testserver", "Host": "evil.attacker.com"})
    r_poison = poison_client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert r_poison.status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    link_text = test_email_outbox.get_messages()[-1]["text_body"]
    assert "http://localhost:5173/reset-password#token=" in link_text
    assert "evil.attacker.com" not in link_text

    # Account throttle (max 3 per 15m -> 4th blocked even across reset_all of IP? Here same IP hits 3 account first)
    rate_limiter.clear_key("pwd_reset_ip:testclient")
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 429

    # IP throttle across distinct non-existent emails (max 5 per 15m)
    rate_limiter.reset_all()
    for i in range(5):
        resp = _origin_client().post("/api/v1/auth/forgot-password", json={"email": f"nonexistent_{i}@test.local"})
        assert resp.status_code == 200
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": "nonexistent_6@test.local"}).status_code == 429

    # Reset verify IP throttling (max 10 per 15m)
    rate_limiter.reset_all()
    for _ in range(10):
        resp = _origin_client().post(
            "/api/v1/auth/reset-password",
            json={"token": "X" * 32, "new_password": "ValidPassword2026!", "confirm_password": "ValidPassword2026!"},
        )
        assert resp.status_code == 400
    assert _origin_client().post(
        "/api/v1/auth/reset-password",
        json={"token": "X" * 32, "new_password": "ValidPassword2026!", "confirm_password": "ValidPassword2026!"},
    ).status_code == 429

    # Email provider failure revokes newly issued token immediately so undelivered tokens are unusable
    rate_limiter.reset_all()
    monkeypatch.setattr(
        email_service,
        "send_password_reset_email",
        lambda **kw: EmailDispatchResult(sent=False, mode="smtp", error_code="SMTPConnectError"),
    )
    fail_dispatch = _origin_client().post("/api/v1/auth/forgot-password", json={"email": email})
    assert fail_dispatch.status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    with SessionLocal() as db:
        usable = (
            db.query(models.PasswordResetToken)
            .filter(
                models.PasswordResetToken.user_id == uid,
                models.PasswordResetToken.used_at.is_(None),
                models.PasswordResetToken.revoked_at.is_(None),
            )
            .count()
        )
        assert usable == 0

    # Disabled mode behaves consistently for existing & nonexistent emails (503)
    rate_limiter.reset_all()
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "disabled")
    r_dis_1 = _origin_client().post("/api/v1/auth/forgot-password", json={"email": email})
    r_dis_2 = _origin_client().post("/api/v1/auth/forgot-password", json={"email": "nobody_else@test.local"})
    assert r_dis_1.status_code == 503
    assert r_dis_2.status_code == 503
    assert r_dis_1.json() == r_dis_2.json()


def test_5a4b_origin_hardening_csrf_change_password_headers_and_redaction(monkeypatch):
    # 1. Missing Origin AND Referer rejected on state-changing requests
    headerless = TestClient(app)
    assert headerless.post("/api/v1/auth/login", json={"email": "analyst@test.local", "password": "x"}).status_code == 403
    assert headerless.post("/api/v1/auth/forgot-password", json={"email": "analyst@test.local"}).status_code == 403
    assert headerless.post("/api/v1/demo-requests", json={"full_name": "A B"}).status_code == 403

    # 2. Origin: null rejected, mismatched port/scheme rejected, valid Referer accepted
    null_origin = TestClient(app, headers={"Origin": "null"})
    assert null_origin.post("/api/v1/auth/forgot-password", json={"email": "analyst@test.local"}).status_code == 403

    bad_port = TestClient(app, headers={"Origin": "http://localhost:9999"})
    assert bad_port.post("/api/v1/auth/forgot-password", json={"email": "analyst@test.local"}).status_code == 403

    valid_ref = TestClient(app, headers={"Referer": "http://localhost:5173/login"})
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    assert valid_ref.post("/api/v1/auth/forgot-password", json={"email": "analyst@test.local"}).status_code == 200

    # 3. 422 Validation response must redact sensitive password & token values
    secret_tok = "SecretTokenShouldNotEcho1234567890"
    v_res = _origin_client().post(
        "/api/v1/auth/reset-password",
        json={"token": secret_tok, "new_password": "Abc1!", "confirm_password": "Abc1!"},
    )
    assert v_res.status_code == 422
    assert "Abc1!" not in v_res.text
    assert "[REDACTED]" in v_res.text

    v_res2 = _origin_client().post(
        "/api/v1/auth/reset-password",
        json={"token": "Z9x8!", "new_password": "ValidPassword2026!", "confirm_password": "ValidPassword2026!"},
    )
    assert v_res2.status_code == 422
    assert "Z9x8!" not in v_res2.text
    assert "[REDACTED]" in v_res2.text

    # 4. Authenticated Change Password + CSRF + session & reset token revocation
    rate_limiter.reset_all()
    chg_email = f"w1_chg_{uuid.uuid4().hex[:6]}@test.local"
    orig_pwd = "ChangeStartPass2026!"
    auth_c, uid = _create_user_and_login(chg_email, orig_pwd)
    assert _origin_client().post("/api/v1/auth/forgot-password", json={"email": chg_email}).status_code == 200

    # Missing CSRF fails 403
    no_csrf = TestClient(app, headers={"Origin": "http://testserver"})
    l_no = no_csrf.post("/api/v1/auth/login", json={"email": chg_email, "password": orig_pwd})
    assert l_no.status_code == 200
    assert no_csrf.post(
        "/api/v1/auth/change-password",
        json={"current_password": orig_pwd, "new_password": "NewChangedPass2026!", "confirm_password": "NewChangedPass2026!"},
    ).status_code == 403

    # Wrong current password fails 400
    assert auth_c.post(
        "/api/v1/auth/change-password",
        json={"current_password": "WrongPassword2026!", "new_password": "NewChangedPass2026!", "confirm_password": "NewChangedPass2026!"},
    ).status_code == 400

    # Valid change succeeds, revokes all sessions & reset tokens, rejects old password, accepts new
    chg_pwd = "VerifiedChangedPass2026!"
    ok_chg = auth_c.post(
        "/api/v1/auth/change-password",
        json={"current_password": orig_pwd, "new_password": chg_pwd, "confirm_password": chg_pwd},
    )
    assert ok_chg.status_code == 200
    assert auth_c.get("/api/v1/auth/me").status_code == 401
    assert no_csrf.get("/api/v1/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.user_id == uid, models.PasswordResetToken.revoked_at.is_(None)
        ).count() == 0
    assert _origin_client().post("/api/v1/auth/login", json={"email": chg_email, "password": chg_pwd}).status_code == 200

    # 5. Security response headers on auth & general API endpoints
    health_res = _origin_client().get("/api/v1/health")
    assert health_res.headers.get("x-content-type-options") == "nosniff"
    assert health_res.headers.get("x-frame-options") == "DENY"
    assert health_res.headers.get("referrer-policy") == "strict-origin-when-cross-origin"


def test_5a4b_error_sanitization_prod_config_health_index_and_migration(auth_client, admin_client, monkeypatch):
    # 1. Generic backend exception responses do not leak raw internal error text
    monkeypatch.setattr(fundamental_agent, "analyze", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("secret sqlite/postgres internal trace")))
    err_res = auth_client.get("/api/v1/agents/fundamental/1")
    assert err_res.status_code == 500
    assert "sqlite" not in err_res.text.lower()
    assert "AGENT_EXECUTION_ERROR" in err_res.text

    monkeypatch.setattr("backend.app.api.routes.admin.check_db_connection", lambda: {"connected": False, "error": "postgres password=leak"})
    adm_err = admin_client.get("/api/v1/admin/overview")
    assert adm_err.status_code == 503
    assert "password=leak" not in adm_err.text
    assert "DB_UNAVAILABLE" in adm_err.text

    # 2. Index benchmark does NOT trigger false-positive "no financial statements" health warning,
    #    while incomplete price sessions on INDEX & missing statements on EQUITY DO remain flagged
    with SessionLocal() as db:
        now = datetime.datetime.now(datetime.timezone.utc)
        idx = models.Stock(
            ticker="IDXHEALTH",
            name="Test Benchmark Index",
            exchange="NSE_INDEX",
            instrument_type="INDEX",
            currency="INR",
            provider_symbol="^IDXHEALTH",
            created_at=now,
            updated_at=now,
        )
        eq_empty = models.Stock(
            ticker="EQEMPTY",
            name="Empty Statements Equity",
            exchange="NSE",
            instrument_type="EQUITY",
            currency="INR",
            provider_symbol="EQEMPTY.NS",
            created_at=now,
            updated_at=now,
        )
        db.add_all([idx, eq_empty])
        db.commit()

        checks = run_automated_integrity_checks(db)["checks"]
        cov = next(c for c in checks if c["check_id"] == "incomplete_financial_coverage")
        assert "IDXHEALTH: no financial statements" not in cov["details"]
        assert "IDXHEALTH: 0/252 market sessions" in cov["details"]
        assert "EQEMPTY: no financial statements" in cov["details"]

    # 3. Production configuration validator catches unsafe settings
    unsafe = Settings(ENVIRONMENT="production", DEBUG=True, COOKIE_SECURE=False, FRONTEND_BASE_URL="http://insecure.example")
    rep = validate_production_security(unsafe)
    assert len(rep["critical_errors"]) >= 3

    # 4. Bounded SlidingWindowRateLimiter eviction check
    lim = SlidingWindowRateLimiter(max_keys=100)
    for k in range(150):
        lim.record_attempt(f"k-{k}", 60)
    assert len(lim._attempts) <= 100

    # 5. Alembic 0012 upgrade & downgrade verification on isolated stock_analyst_test
    cfg = Config("backend/alembic.ini")
    command.downgrade(cfg, "0011_phase4_governance")
    assert "password_reset_tokens" not in inspect(engine).get_table_names()
    command.upgrade(cfg, "head")
    assert "password_reset_tokens" in inspect(engine).get_table_names()
