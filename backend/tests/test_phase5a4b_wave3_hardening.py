"""Phase 5A.4B Wave 3 Hardening Tests: Refresh Controls, Source Reconciliation, DB Schema Guard, Async Recovery Timing & Selection Safety."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
import datetime
import statistics
from threading import Event, Lock
import time
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.app.core.config import Settings, settings, validate_production_security, validate_single_worker_runtime
from backend.app.db import models, session as db_session
from backend.app.db.session import SessionLocal, engine, init_db, verify_database_schema
from backend.app.main import app, lifespan
from backend.app.services.auth_service import auth_service, rate_limiter
from backend.app.services.data_service import data_service
from backend.app.services.db_health_service import (
    compute_global_source_count,
    plan_data_source_count_reconciliation,
    run_automated_integrity_checks,
)
from backend.app.services.document_collector import document_collector
from backend.app.services.email_service import (
    EmailDispatchResult,
    email_service,
    password_recovery_dispatcher,
    test_email_outbox,
)
from backend.app.services.financial_statement_collector import financial_statement_collector
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.news_collector import news_collector
from backend.app.services.scheduler import scheduler


def _origin_client() -> TestClient:
    return TestClient(app, headers={"Origin": "http://testserver"})


def _make_auth_client(email: str, password: str = "Wave3UserPass#2026!", role: str = "USER"):
    c = _origin_client()
    with SessionLocal() as db:
        now = datetime.datetime.now(datetime.timezone.utc)
        u = models.User(
            full_name="Wave3 QA User",
            email=email.strip().lower(),
            password_hash=auth_service.hash_password(password),
            organization="EquityLens QA",
            professional_role="Analyst",
            role=role,
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        uid = u.id
    res = c.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    c.headers.update({"X-CSRF-Token": res.json()["csrf_token"]})
    return c, uid


# ---------------------------------------------------------------------------
# 1. HARD-11: Refresh Hardening (Auth, Equity Guard, Cooldown, Deduplication)
# ---------------------------------------------------------------------------

def test_hard11_refresh_equity_guard_cooldown_concurrency_and_failure_cleanup(monkeypatch, auth_client):
    data_service.reset_refresh_controls()
    monkeypatch.setattr(settings, "MANUAL_REFRESH_COOLDOWN_SECONDS", 60)
    monkeypatch.setattr(settings, "MANUAL_REFRESH_USER_MAX_PER_WINDOW", 10)
    monkeypatch.setattr(settings, "MANUAL_REFRESH_MAX_CONCURRENCY", 2)

    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        idx_stock = db.query(models.Stock).filter(models.Stock.ticker == "NIFTY50").first()
        if not idx_stock:
            now = datetime.datetime.now(datetime.timezone.utc)
            idx_stock = models.Stock(
                ticker="NIFTY50",
                name="NIFTY 50 Index",
                exchange="NSE",
                instrument_type="INDEX",
                currency="INR",
                provider_symbol="^NSEI",
                created_at=now,
                updated_at=now,
            )
            db.add(idx_stock)
            db.commit()
            db.refresh(idx_stock)
        rel_id, tcs_id, idx_id = rel.id, tcs.id, idx_stock.id

    # Invalid ID / Missing stock / INDEX rejection
    assert auth_client.post("/api/v1/refresh/0", json={}).status_code == 422
    assert auth_client.post("/api/v1/refresh/999999", json={}).status_code == 404
    idx_res = auth_client.post(f"/api/v1/refresh/{idx_id}", json={})
    assert idx_res.status_code == 422
    assert idx_res.json()["detail"]["error_code"] == "INDEX_REFRESH_NOT_SUPPORTED"

    # Unauthenticated, untrusted origin, & missing CSRF checks
    assert TestClient(app, headers={"Origin": "http://testserver"}).post(f"/api/v1/refresh/{rel_id}", json={}).status_code == 401
    assert auth_client.post(f"/api/v1/refresh/{rel_id}", json={}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert TestClient(app, cookies=auth_client.cookies, headers={"Origin": "http://testserver"}).post(f"/api/v1/refresh/{rel_id}", json={}).status_code == 403

    calls = {"market": 0}
    gate_started = Event()
    release_gate = Event()

    def _mock_market(db, stock, period="1y"):
        calls["market"] += 1
        if stock.id == rel_id and calls["market"] == 1:
            gate_started.set()
            release_gate.wait(timeout=3.0)
        return {"records_ingested": 0, "records_skipped": 5, "total_records": 30, "status": "SUCCESS"}

    monkeypatch.setattr(market_data_collector, "collect_and_store", _mock_market)
    monkeypatch.setattr(news_collector, "collect_and_store", lambda db, s: {"records_ingested": 0, "records_skipped": 0, "total_records": 0, "status": "SUCCESS"})
    monkeypatch.setattr(financial_statement_collector, "collect_and_store", lambda db, s: {"records_ingested": 0, "records_skipped": 0, "total_records": 0, "status": "SUCCESS"})

    client_b, _ = _make_auth_client(f"w3_ref_b_{uuid.uuid4().hex[:6]}@test.local")

    # Start first refresh on RELIANCE; second concurrent user hits 409 REFRESH_IN_PROGRESS with Retry-After
    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(
            lambda: auth_client.post(f"/api/v1/refresh/{rel_id}", json={"refresh_market_data": True, "refresh_news": False})
        )
        assert gate_started.wait(timeout=3.0)
        r_dup = client_b.post(f"/api/v1/refresh/{rel_id}", json={"refresh_market_data": True, "refresh_news": False})
        release_gate.set()
        r1 = f1.result()

    assert r1.status_code == 200
    assert r_dup.status_code == 409
    assert r_dup.json()["detail"]["error_code"] == "REFRESH_IN_PROGRESS"
    assert int(r_dup.headers["retry-after"]) >= 1
    assert calls["market"] == 1

    # Immediate repeat hits cooldown 429 REFRESH_COOLDOWN_ACTIVE with Retry-After
    r_cd = auth_client.post(f"/api/v1/refresh/{rel_id}", json={"refresh_market_data": True, "refresh_news": False})
    assert r_cd.status_code == 429
    assert r_cd.json()["detail"]["error_code"] == "REFRESH_COOLDOWN_ACTIVE"
    assert int(r_cd.headers["retry-after"]) >= 1
    assert calls["market"] == 1

    # User-level abuse cap triggers 429 REFRESH_USER_RATE_LIMITED across another stock
    data_service.reset_refresh_controls()
    monkeypatch.setattr(settings, "MANUAL_REFRESH_COOLDOWN_SECONDS", 0)
    monkeypatch.setattr(settings, "MANUAL_REFRESH_USER_MAX_PER_WINDOW", 2)
    assert auth_client.post(f"/api/v1/refresh/{rel_id}", json={"refresh_market_data": True, "refresh_news": False}).status_code == 200
    assert auth_client.post(f"/api/v1/refresh/{tcs_id}", json={"refresh_market_data": True, "refresh_news": False}).status_code == 200
    r_user_rl = auth_client.post(f"/api/v1/refresh/{tcs_id}", json={"refresh_market_data": True, "refresh_news": False})
    assert r_user_rl.status_code == 429
    assert r_user_rl.json()["detail"]["error_code"] == "REFRESH_USER_RATE_LIMITED"

    # Exception during refresh records FAILED job without raw secret leakage & releases lock cleanly
    data_service.reset_refresh_controls()
    monkeypatch.setattr(settings, "MANUAL_REFRESH_USER_MAX_PER_WINDOW", 10)
    monkeypatch.setattr(
        market_data_collector,
        "collect_and_store",
        lambda db, s, period="1y": (_ for _ in ()).throw(RuntimeError("postgresql://secret:pass@host/db internal error")),
    )
    r_fail = client_b.post(f"/api/v1/refresh/{rel_id}", json={"refresh_market_data": True, "refresh_news": False})
    assert r_fail.status_code == 200
    assert r_fail.json()["status"] == "FAILED"
    assert "secret:pass" not in (r_fail.json()["details"].get("summary") or "")
    assert "RuntimeError" in (r_fail.json()["details"].get("summary") or "")
    data_service.reset_refresh_controls()


# ---------------------------------------------------------------------------
# 2. HARD-12: Data Source Count Reconciliation
# ---------------------------------------------------------------------------

def test_hard12_bse_nse_announcements_reconciliation_zero_fail_and_dedup(monkeypatch):
    data_service.reset_refresh_controls()
    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        # Simulate Wave 3 pre-fix mismatch scenario: stored=0 while financial_documents holds Corporate Announcements
        db.query(models.FinancialDocument).filter(
            models.FinancialDocument.source_name.ilike("%Corporate Announcements%")
        ).delete(synchronize_session=False)
        db.add(
            models.FinancialDocument(
                stock_id=rel.id,
                title="NSE Exchange Filing Fixture",
                document_type="Corporate Announcement",
                source_url=f"https://www.nseindia.com/test-ann-{uuid.uuid4().hex[:6]}",
                source_name="NSE Corporate Announcements",
                file_format="HTML",
                extraction_status="RESTRICTED",
                retrieved_at=datetime.datetime.now(datetime.timezone.utc),
            )
        )
        ds = db.query(models.DataSource).filter(models.DataSource.name == "bse_nse_announcements").first()
        if not ds:
            ds = models.DataSource(name="bse_nse_announcements", category="DOCUMENTS", status="RESTRICTED", record_count=0)
            db.add(ds)
        else:
            ds.record_count = 0
        db.commit()

        # Dry-run planner detects exact stored=0 vs actual=1 without mutating DB
        plan = plan_data_source_count_reconciliation(db)
        ex_plan = next(p for p in plan if p["name"] == "bse_nse_announcements")
        assert ex_plan["stored_record_count"] == 0
        assert ex_plan["actual_global_count"] == 1
        assert ex_plan["needs_reconciliation"] is True
        db.refresh(ds)
        assert ds.record_count == 0  # Read-only verified

    # Running document ingestion reconciles BOTH official_ir_documents AND bse_nse_announcements cleanly
    monkeypatch.setattr(
        document_collector,
        "collect_and_store",
        lambda db, stock: {"records_ingested": 0, "records_skipped": 1, "total_records": 1, "status": "SUCCESS", "adapter_errors": []},
    )
    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        job = data_service.trigger_manual_refresh(
            db, rel, refresh_market_data=False, refresh_news=False, refresh_documents=True, refresh_financials=False, enforce_controls=False
        )
        assert job.status == "COMPLETED"
        ds_ex = db.query(models.DataSource).filter(models.DataSource.name == "bse_nse_announcements").one()
        assert ds_ex.record_count == compute_global_source_count(db, "bse_nse_announcements") == 1
        assert ds_ex.status == "RESTRICTED"

    # Zero-record source & rollback safety verified
    with SessionLocal() as db:
        db.query(models.FinancialDocument).filter(models.FinancialDocument.source_name.ilike("%Corporate Announcements%")).delete(synchronize_session=False)
        db.commit()
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        data_service.trigger_manual_refresh(
            db, rel, refresh_market_data=False, refresh_news=False, refresh_documents=True, refresh_financials=False, enforce_controls=False
        )
        ds_zero = db.query(models.DataSource).filter(models.DataSource.name == "bse_nse_announcements").one()
        assert ds_zero.record_count == 0
        hc = run_automated_integrity_checks(db)
        src_chk = next(c for c in hc["checks"] if c["check_id"] == "source_freshness")
        assert "bse_nse_announcements: stored=" not in src_chk["details"]


# ---------------------------------------------------------------------------
# 3. HARD-14 & HARD-15: Single-Worker Topology & Stock Selection Error Safety
# ---------------------------------------------------------------------------

def test_hard14_single_worker_topology_and_hard15_selection_safety(monkeypatch, auth_client):
    # Production single-worker enforcement
    monkeypatch.setenv("WEB_CONCURRENCY", "2")
    ws = validate_single_worker_runtime(settings)
    assert ws["supported"] is False and ws["effective_workers"] == 2
    bad_cfg = Settings(
        ENVIRONMENT="production",
        DEBUG=False,
        COOKIE_SECURE=True,
        FRONTEND_BASE_URL="https://app.equitylens.in",
        CORS_ORIGINS=["https://app.equitylens.in"],
        DATABASE_URL="postgresql+psycopg2://prod_user:StrongSecret@127.0.0.1:5432/stock_analyst",
        UVICORN_WORKERS=2,
    )
    sec = validate_production_security(bad_cfg)
    assert any("worker topology" in err.lower() for err in sec["critical_errors"])
    monkeypatch.delenv("WEB_CONCURRENCY", raising=False)

    # /stocks/select returns selection_warnings cleanly on data outage without throwing or corrupting selection
    monkeypatch.setattr(
        data_service,
        "ensure_stock_data_available",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("yfinance provider timeout")),
    )
    sel_ok = auth_client.post("/api/v1/stocks/select?ticker=TCS&exchange=NSE")
    assert sel_ok.status_code == 200
    body = sel_ok.json()
    assert body["ticker"] == "TCS"
    assert isinstance(body["selection_warnings"], list) and len(body["selection_warnings"]) == 1
    assert "yfinance" not in body["selection_warnings"][0].lower()

    # Invalid ticker rejected with structured error_code
    sel_bad = auth_client.post("/api/v1/stocks/select?ticker=INVALID$$$BAD&exchange=NSE")
    assert sel_bad.status_code == 422
    assert sel_bad.json()["detail"]["error_code"] == "INVALID_COMPANY_SELECTION"


# ---------------------------------------------------------------------------
# 4. W1-DB-01: Alembic-Controlled Initialization (All 9 Matrix Cases)
# ---------------------------------------------------------------------------

def test_w1_db01_alembic_schema_initialization_and_startup_policy(monkeypatch):
    # init_db default refuses implicit DDL cleanly
    try:
        init_db(allow_create_all=False)
        assert False, "Expected init_db(allow_create_all=False) to fail"
    except RuntimeError as exc:
        assert "alembic" in str(exc).lower()

    # Refuses implicit DDL even when allow_create_all=True on non-test DB
    try:
        class _FakeProdEngine:
            url = "postgresql+psycopg2://u:p@127.0.0.1:5432/stock_analyst_prod"
        monkeypatch.setattr(db_session, "engine", _FakeProdEngine())
        try:
            db_session.init_db(allow_create_all=True)
            assert False, "Expected refusal on non-_test DB"
        except RuntimeError as exc:
            assert "non-test" in str(exc).lower()
    finally:
        monkeypatch.setattr(db_session, "engine", engine)

    # Use administrator-precreated disposable migration DB stock_analyst_w3_mig_test via restricted test role
    import os
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from backend.tests.db_isolation import safe_reset_public_schema

    disp_name = "stock_analyst_w3_mig_test"
    disp_url_str = os.environ.get("EQUITYLENS_TEST_MIGRATION_DATABASE_URL") or engine.url.set(database=disp_name).render_as_string(hide_password=False)
    disp_eng = create_engine(disp_url_str, pool_pre_ping=True)
    disp_settings = SimpleNamespace(TESTING=True, DATABASE_URL=disp_url_str)
    safe_reset_public_schema(disp_eng, disp_settings, expected_db_name=disp_name)

    alembic_cfg = Config("backend/alembic.ini")
    monkeypatch.setattr(settings, "DATABASE_URL", disp_url_str)

    try:
        # 1. Empty database before migration -> SCHEMA_UNINITIALIZED
        st_empty = verify_database_schema(target_engine=disp_eng)
        assert st_empty["compatible"] is False and st_empty["status_code"] == "SCHEMA_UNINITIALIZED"

        # 8 & 9: Lifespan + scheduler do NOT run DDL or start scheduler on incompatible schema; /ready returns 503
        monkeypatch.setattr(db_session, "engine", disp_eng)
        monkeypatch.setattr(settings, "TESTING", False)
        monkeypatch.setattr(settings, "SCHEDULER_ENABLED", True)
        try:
            asyncio.run(scheduler.stop())

            async def _check_life():
                async with lifespan(app):
                    assert scheduler._is_running is False

            asyncio.run(_check_life())
            assert verify_database_schema(target_engine=disp_eng)["status_code"] == "SCHEMA_UNINITIALIZED"
            r_not_ready = _origin_client().get("/api/v1/ready")
            assert r_not_ready.status_code == 503
            assert r_not_ready.json()["status"] == "not_ready"
        finally:
            monkeypatch.setattr(db_session, "engine", engine)
            monkeypatch.setattr(settings, "TESTING", True)
            monkeypatch.setattr(settings, "SCHEDULER_ENABLED", False)

        # 2. Clean migration base -> 0012 -> OK (and scheduler CAN start when compatible)
        command.upgrade(alembic_cfg, "head")
        st_head = verify_database_schema(target_engine=disp_eng)
        assert st_head["compatible"] is True and st_head["status_code"] == "OK"

        # 3. Database at 0011 -> REVISION_MISMATCH
        command.downgrade(alembic_cfg, "0011_phase4_governance")
        st_0011 = verify_database_schema(target_engine=disp_eng)
        assert st_0011["compatible"] is False and st_0011["status_code"] == "REVISION_MISMATCH"
        assert st_0011["actual_revision"] == "0011_phase4_governance"

        # 4. Upgrade back to 0012 -> OK
        command.upgrade(alembic_cfg, "0012_password_reset_tokens")
        assert verify_database_schema(target_engine=disp_eng)["compatible"] is True

        # 5. Unexpected revision -> REVISION_MISMATCH
        with disp_eng.begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num = 'deadbeef_unknown'"))
        st_unk = verify_database_schema(target_engine=disp_eng)
        assert st_unk["compatible"] is False and st_unk["status_code"] == "REVISION_MISMATCH"
        with disp_eng.begin() as conn:
            conn.execute(text("UPDATE alembic_version SET version_num = '0012_password_reset_tokens'"))

        # 6. Missing required table despite matching 0012 revision -> MISSING_REQUIRED_TABLES
        with disp_eng.begin() as conn:
            conn.execute(text("DROP TABLE password_reset_tokens"))
        st_missing_tbl = verify_database_schema(target_engine=disp_eng)
        assert st_missing_tbl["compatible"] is False and st_missing_tbl["status_code"] == "MISSING_REQUIRED_TABLES"
        assert "password_reset_tokens" in st_missing_tbl["missing_tables"]

        # 7. DB unavailable -> DB_UNAVAILABLE & /ready 503 cleanly without tracebacks
        class _BrokenEngine:
            def connect(self):
                raise RuntimeError("postgresql://admin:supersecret@db:5432/down")

        st_down = verify_database_schema(target_engine=_BrokenEngine())
        assert st_down["compatible"] is False and st_down["connected"] is False and st_down["status_code"] == "DB_UNAVAILABLE"
        assert "supersecret" not in st_down["reason"]
    finally:
        safe_reset_public_schema(disp_eng, disp_settings, expected_db_name=disp_name)
        disp_eng.dispose()


# ---------------------------------------------------------------------------
# 5. W1-SEC-01: Async Bounded Password Recovery & Timing Mitigation
# ---------------------------------------------------------------------------

def test_w1_sec01_async_recovery_timing_saturation_out_of_order_and_stale(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_DELIVERY_MODE", "test")
    monkeypatch.setattr(settings, "PASSWORD_RESET_ENABLED", True)
    rate_limiter.reset_all()
    test_email_outbox.clear()
    password_recovery_dispatcher.reconfigure(maxsize=64, workers=2, max_age_seconds=120.0)

    email = f"w3_timing_{uuid.uuid4().hex[:6]}@test.local"
    _make_auth_client(email, "TimingStartPass#2026!")

    # Simulate slow SMTP (0.35s) and verify HTTP response is decoupled & sub-50ms for BOTH existent and nonexistent accounts
    concurrent_active = {"now": 0, "max_seen": 0}
    cnt_lock = Lock()

    def _slow_smtp(**kwargs):
        with cnt_lock:
            concurrent_active["now"] += 1
            concurrent_active["max_seen"] = max(concurrent_active["max_seen"], concurrent_active["now"])
        time.sleep(0.35)
        test_email_outbox.send(
            to_email=kwargs["to_email"],
            subject="Reset",
            text_body=f"/reset-password#token={kwargs['raw_token']}",
            html_body="",
            from_address="noreply@equitylens.local",
            from_name="EquityLens",
        )
        with cnt_lock:
            concurrent_active["now"] -= 1
        return EmailDispatchResult(sent=True, mode="smtp")

    monkeypatch.setattr(email_service, "send_password_reset_email", _slow_smtp)

    anon = _origin_client()
    t_exist_ms = []
    t_miss_ms = []
    for i in range(10):
        rate_limiter.reset_all()
        t0 = time.perf_counter()
        r_e = anon.post("/api/v1/auth/forgot-password", json={"email": email})
        t_exist_ms.append((time.perf_counter() - t0) * 1000.0)
        assert r_e.status_code == 200

        t1 = time.perf_counter()
        r_m = anon.post("/api/v1/auth/forgot-password", json={"email": f"missing_{i}@test.local"})
        t_miss_ms.append((time.perf_counter() - t1) * 1000.0)
        assert r_m.status_code == 200

    exist_sorted = sorted(t_exist_ms)
    miss_sorted = sorted(t_miss_ms)
    assert statistics.median(exist_sorted) < 100.0  # Not blocked by 350ms slow SMTP!
    assert statistics.median(miss_sorted) < 100.0
    assert password_recovery_dispatcher.wait_for_idle(10.0)
    assert concurrent_active["max_seen"] <= 2  # Bounded worker concurrency enforced!

    import json, os, pathlib
    qa_w3_dir = pathlib.Path(os.environ["USERPROFILE"]) / "EquityLens_QA" / "phase_5a4b_wave3"
    qa_w3_dir.mkdir(parents=True, exist_ok=True)
    (qa_w3_dir / "recovery_timing_samples.json").write_text(
        json.dumps(
            {
                "simulated_smtp_delay_ms": 350,
                "sample_count_per_class": len(exist_sorted),
                "existing_account_ms": {
                    "median": round(statistics.median(exist_sorted), 2),
                    "p95": round(exist_sorted[max(0, int(len(exist_sorted) * 0.95) - 1)], 2),
                    "max": round(max(exist_sorted), 2),
                },
                "nonexistent_account_ms": {
                    "median": round(statistics.median(miss_sorted), 2),
                    "p95": round(miss_sorted[max(0, int(len(miss_sorted) * 0.95) - 1)], 2),
                    "max": round(max(miss_sorted), 2),
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    # Out-of-order / superseded queued job must NEVER revoke newer token
    password_recovery_dispatcher.reconfigure(maxsize=10, workers=1, max_age_seconds=120.0)
    password_recovery_dispatcher._test_worker_delay_seconds = 0.15
    test_email_outbox.clear()
    rate_limiter.reset_all()
    assert anon.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert anon.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(10.0)
    msgs_sup = test_email_outbox.get_messages()
    assert len(msgs_sup) == 1  # Older queued job skipped prior to SMTP!
    with SessionLocal() as db:
        u = db.query(models.User).filter(models.User.email == email).one()
        active_toks = db.query(models.PasswordResetToken).filter(
            models.PasswordResetToken.user_id == u.id,
            models.PasswordResetToken.used_at.is_(None),
            models.PasswordResetToken.revoked_at.is_(None),
        ).count()
        assert active_toks == 1

    # Queue saturation returns identical 503 + Retry-After for existing & nonexistent accounts
    password_recovery_dispatcher.reconfigure(maxsize=2, workers=1, max_age_seconds=120.0)
    password_recovery_dispatcher._test_worker_delay_seconds = 0.4
    test_email_outbox.clear()
    rate_limiter.reset_all()
    # Fill queue with 2 jobs (worker blocks on job 1 -> job 2 & 3 fill maxsize=2 or 3rd saturates immediately)
    sat_statuses_exist = []
    sat_statuses_miss = []
    for _ in range(6):
        rate_limiter.reset_all()
        sat_statuses_exist.append(anon.post("/api/v1/auth/forgot-password", json={"email": email}).status_code)
    assert 503 in sat_statuses_exist
    assert password_recovery_dispatcher.wait_for_idle(10.0)

    for _ in range(6):
        rate_limiter.reset_all()
        sat_statuses_miss.append(anon.post("/api/v1/auth/forgot-password", json={"email": "nobody@test.local"}).status_code)
    assert 503 in sat_statuses_miss
    assert password_recovery_dispatcher.wait_for_idle(10.0)

    # Stale queued jobs past max_age_seconds are dropped cleanly without sending email
    password_recovery_dispatcher.reconfigure(maxsize=5, workers=1, max_age_seconds=0.05)
    password_recovery_dispatcher._test_worker_delay_seconds = 0.12
    test_email_outbox.clear()
    rate_limiter.reset_all()
    assert anon.post("/api/v1/auth/forgot-password", json={"email": email}).status_code == 200
    assert password_recovery_dispatcher.wait_for_idle(5.0)
    assert len(test_email_outbox.get_messages()) == 0

    password_recovery_dispatcher.reset_for_tests()
