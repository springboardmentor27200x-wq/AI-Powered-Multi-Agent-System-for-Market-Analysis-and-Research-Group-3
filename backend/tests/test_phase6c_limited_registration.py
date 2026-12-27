"""Isolated PostgreSQL regression & concurrency verification for Phase 6C.7 limited registration."""

from concurrent.futures import ThreadPoolExecutor
import datetime
import threading
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.auth_service import auth_service, rate_limiter
from backend.app.api.routes.auth import CAPACITY_REACHED_MESSAGE


def _cleanup_non_seed_users():
    db = SessionLocal()
    try:
        extra = db.query(models.User).filter(
            ~models.User.email.in_(["analyst@test.local", "admin@test.local"])
        ).all()
        for u in extra:
            db.delete(u)
        db.commit()
    finally:
        db.close()


@pytest.fixture
def isolated_user_pool(monkeypatch):
    _cleanup_non_seed_users()
    monkeypatch.setattr(settings, "PUBLIC_REGISTRATION_ENABLED", True)
    monkeypatch.setattr(settings, "ACADEMIC_DEMO_MODE", False)
    monkeypatch.setattr(settings, "MAX_REGISTERED_USERS", 10)
    rate_limiter.reset_all()
    yield
    _cleanup_non_seed_users()
    rate_limiter.reset_all()


def _reg_payload(idx: int, email_override: str = None):
    email = email_override or f"cap_user_{idx}@example.com"
    return {
        "full_name": f"Capacity Tester {idx}",
        "email": email,
        "organization": "EquityLens QA",
        "professional_role": "Analyst",
        "password": f"CapTestPass!2026_{idx}",
        "confirm_password": f"CapTestPass!2026_{idx}",
        "accepted_terms": True,
    }


def test_capacity_lifecycle_duplicate_admin_exclusion_login_and_isolation(isolated_user_pool):
    client = TestClient(app, headers={"Origin": "http://testserver"})

    # Confirm 1 seeded standard USER + 1 seeded ADMIN initially; /access-policy leaks zero PII
    pol = client.get("/api/v1/auth/access-policy")
    assert pol.status_code == 200
    pol_data = pol.json()
    assert pol_data["public_registration_enabled"] is True
    assert pol_data["registration_capacity_reached"] is False
    assert pol_data["registration_open"] is True
    assert "users" not in str(pol_data).lower() and "@" not in str(pol_data)

    # Create a second ADMIN account; must NOT count against standard USER limit
    db = SessionLocal()
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        db.add(models.User(
            full_name="Second Admin",
            email="admin2@test.local",
            password_hash=auth_service.hash_password("SecondAdminPass!2026"),
            role="ADMIN",
            is_active=True,
            created_at=now,
            updated_at=now,
        ))
        db.commit()
    finally:
        db.close()

    # Register users 2..9 (below capacity)
    for idx in range(2, 10):
        res = client.post("/api/v1/auth/register", json=_reg_payload(idx))
        assert res.status_code == 201, res.text
        assert res.json()["user"]["role"] == "USER"

    # Verify duplicate email rejection below capacity (still 9 standard USERs)
    dup = client.post("/api/v1/auth/register", json=_reg_payload(2))
    assert dup.status_code == 409

    db = SessionLocal()
    try:
        assert auth_service.get_standard_user_count(db) == 9
    finally:
        db.close()

    # Register 10th standard user (boundary success)
    res_10 = client.post("/api/v1/auth/register", json=_reg_payload(10))
    assert res_10.status_code == 201, res_10.text
    assert res_10.json()["user"]["role"] == "USER"

    # Access policy now reports capacity reached without exposing PII
    pol_full = client.get("/api/v1/auth/access-policy")
    assert pol_full.status_code == 200
    assert pol_full.json() == {
        "public_registration_enabled": True,
        "academic_demo_mode": False,
        "registration_capacity_reached": True,
        "registration_open": False,
    }

    # 11th registration must fail with exact required message
    res_11 = client.post("/api/v1/auth/register", json=_reg_payload(11))
    assert res_11.status_code == 403
    assert res_11.json()["detail"] == CAPACITY_REACHED_MESSAGE

    # Simulate backend restart (clear in-memory rate limiter + fresh TestClient + fresh DB query)
    rate_limiter.reset_all()
    fresh_client = TestClient(app, headers={"Origin": "http://testserver"})
    res_11_after_restart = fresh_client.post("/api/v1/auth/register", json=_reg_payload(12))
    assert res_11_after_restart.status_code == 403
    assert res_11_after_restart.json()["detail"] == CAPACITY_REACHED_MESSAGE

    # Existing standard user and admin still log in normally at capacity
    login_u10 = fresh_client.post(
        "/api/v1/auth/login",
        json={"email": "cap_user_10@example.com", "password": "CapTestPass!2026_10"},
    )
    assert login_u10.status_code == 200
    assert login_u10.json()["user"]["role"] == "USER"

    # Verify standard user isolation (cannot access admin overview)
    adm_attempt = fresh_client.get("/api/v1/admin/overview")
    assert adm_attempt.status_code == 403

    # Separate standard user cannot view user 10's private watchlist
    u10_csrf = login_u10.json()["csrf_token"]
    wl_add = fresh_client.post(
        "/api/v1/watchlist",
        json={"stock_id": 1},
        headers={"X-CSRF-Token": u10_csrf},
    )
    assert wl_add.status_code in (200, 201)

    other_client = TestClient(app, headers={"Origin": "http://testserver"})
    login_u2 = other_client.post(
        "/api/v1/auth/login",
        json={"email": "cap_user_2@example.com", "password": "CapTestPass!2026_2"},
    )
    assert login_u2.status_code == 200
    wl_u2 = other_client.get("/api/v1/watchlist")
    assert wl_u2.status_code == 200
    assert wl_u2.json().get("items", []) == []

    # Admin login also continues normally at capacity
    adm_client = TestClient(app, headers={"Origin": "http://testserver"})
    adm_login = adm_client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.local", "password": "AdminPassphrase2026!"},
    )
    assert adm_login.status_code == 200
    assert adm_login.json()["user"]["role"] == "ADMIN"

    db = SessionLocal()
    try:
        assert auth_service.get_standard_user_count(db) == 10
    finally:
        db.close()


def test_concurrent_postgresql_service_and_http_registration_never_exceeds_limit(isolated_user_pool):
    # Pre-seed 7 additional USERs + 1 seeded = 8 standard USERs (2 slots remaining)
    db = SessionLocal()
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        for i in range(2, 9):
            db.add(models.User(
                full_name=f"Seeded User {i}",
                email=f"conc_seed_{i}@example.com",
                password_hash=auth_service.hash_password(f"SeedPass!2026_{i}"),
                role="USER",
                is_active=True,
                created_at=now,
                updated_at=now,
            ))
        db.commit()
        assert auth_service.get_standard_user_count(db) == 8
    finally:
        db.close()

    # Phase 1: 8 simultaneous service-level PostgreSQL transactions competing for 2 slots
    barrier = threading.Barrier(8)

    def attempt_service_reg(idx: int):
        s = SessionLocal()
        try:
            barrier.wait(timeout=10)
            u = auth_service.register_user(
                db=s,
                full_name=f"Race Service {idx}",
                email=f"race_svc_{idx}@example.com",
                password=f"RacePass!2026_{idx}",
            )
            return ("OK", u.id)
        except ValueError as e:
            return ("ERR", str(e))
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt_service_reg, range(8)))

    ok_count = sum(1 for status, _ in results if status == "OK")
    cap_err_count = sum(1 for status, msg in results if status == "ERR" and msg == "REGISTRATION_CAPACITY_REACHED")
    assert ok_count == 2, f"Expected 2 wins, got {results}"
    assert cap_err_count == 6, f"Expected 6 capacity rejections, got {results}"

    db = SessionLocal()
    try:
        assert auth_service.get_standard_user_count(db) == 10
    finally:
        db.close()

    # Phase 2: Delete 1 standard user (9/10), then fire 6 simultaneous HTTP POST /register requests
    db = SessionLocal()
    try:
        victim = db.query(models.User).filter(models.User.email == "conc_seed_2@example.com").first()
        assert victim is not None
        db.delete(victim)
        db.commit()
        assert auth_service.get_standard_user_count(db) == 9
    finally:
        db.close()

    http_barrier = threading.Barrier(6)

    def attempt_http_reg(idx: int):
        c = TestClient(app, headers={"Origin": "http://testserver"})
        http_barrier.wait(timeout=10)
        r = c.post("/api/v1/auth/register", json=_reg_payload(idx, f"race_http_{idx}@example.com"))
        return r.status_code, r.json().get("detail")

    with ThreadPoolExecutor(max_workers=6) as pool:
        http_results = list(pool.map(attempt_http_reg, range(6)))

    created = [r for r in http_results if r[0] == 201]
    rejected = [r for r in http_results if r[0] == 403 and r[1] == CAPACITY_REACHED_MESSAGE]
    assert len(created) == 1, f"Expected 1 HTTP 201, got {http_results}"
    assert len(rejected) == 5, f"Expected 5 HTTP 403 capacity rejections, got {http_results}"

    db = SessionLocal()
    try:
        assert auth_service.get_standard_user_count(db) == 10
    finally:
        db.close()
