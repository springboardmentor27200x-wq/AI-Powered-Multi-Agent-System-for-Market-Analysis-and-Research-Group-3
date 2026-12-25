"""Final Sprint Phase 2 isolated tests for Personal Stock Watchlist & Observatory workflow serialization."""

import datetime
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app


def _register_and_login(client: TestClient, email: str, name: str, password: str = "StrongPass!2026"):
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


def _login_existing(client: TestClient, email: str, password: str = "StrongPass!2026") -> str:
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client.cookies.get("equitylens_csrf") or ""


def test_watchlist_requires_authentication_and_csrf():
    client = TestClient(app, headers={"Origin": "http://testserver"})

    res_unauth = client.get("/api/v1/watchlist")
    assert res_unauth.status_code == 401

    csrf = _register_and_login(client, "wl_csrf@example.com", "Watchlist CSRF User")
    with SessionLocal() as db:
        reliance = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert reliance is not None
        reliance_id = reliance.id

    # Missing CSRF header on mutation must fail with 403
    no_csrf = client.post(
        "/api/v1/watchlist",
        json={"stock_id": reliance_id},
    )
    assert no_csrf.status_code == 403

    # Untrusted Origin header on mutation must fail with 403
    bad_origin = client.post(
        "/api/v1/watchlist",
        json={"stock_id": reliance_id},
        headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example.com"},
    )
    assert bad_origin.status_code == 403


def test_watchlist_crud_idempotency_persistence_and_no_side_effects():
    client = TestClient(app, headers={"Origin": "http://testserver"})
    csrf = _register_and_login(client, "wl_owner@example.com", "Watchlist Owner")

    with SessionLocal() as db:
        reliance = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert reliance is not None
        reliance_id = reliance.id
        sh_before = db.query(models.SearchHistory).count()
        rt_before = db.query(models.ResearchTask).count()
        wf_before = db.query(models.WorkflowExecution).count()

    # 1. Add by stock_id
    add1 = client.post(
        "/api/v1/watchlist",
        json={"stock_id": reliance_id},
        headers={"X-CSRF-Token": csrf},
    )
    assert add1.status_code == 200, add1.text
    body1 = add1.json()
    assert body1["already_existed"] is False
    assert body1["item"]["ticker"] == "RELIANCE"
    assert body1["item"]["latest_price"] is not None
    assert body1["item"]["freshness_status"] != "NO_DATA"

    # 2. Repeated add AND concurrent duplicate insert attempts remain idempotent (exact 1 DB row)
    def _post_dup():
        return client.post(
            "/api/v1/watchlist",
            json={"ticker": "RELIANCE", "exchange": "NSE"},
            headers={"X-CSRF-Token": csrf},
        )

    with ThreadPoolExecutor(max_workers=3) as pool:
        dup_responses = list(pool.map(lambda _: _post_dup(), range(3)))
    for resp in dup_responses:
        assert resp.status_code == 200, resp.text
        assert resp.json()["already_existed"] is True

    # 3. Add validated stock from master symbol table without stored market prices (INFY)
    add_infy = client.post(
        "/api/v1/watchlist",
        json={"ticker": "INFY", "exchange": "NSE"},
        headers={"X-CSRF-Token": csrf},
    )
    assert add_infy.status_code == 200, add_infy.text
    infy_item = add_infy.json()["item"]
    assert infy_item["ticker"] == "INFY"
    assert infy_item["latest_price"] is None
    assert infy_item["change"] is None
    assert infy_item["freshness_status"] == "NO_DATA"

    # 4. Reject unvalidated / unknown ticker cleanly without inserting stock row
    bad_stock = client.post(
        "/api/v1/watchlist",
        json={"ticker": "NONEXISTENT999", "exchange": "NSE"},
        headers={"X-CSRF-Token": csrf},
    )
    assert bad_stock.status_code == 404

    # 5. Verify zero artificial search_history, research_tasks, or workflow_executions
    with SessionLocal() as db:
        assert db.query(models.SearchHistory).count() == sh_before
        assert db.query(models.ResearchTask).count() == rt_before
        assert db.query(models.WorkflowExecution).count() == wf_before

    # 6. Logout and login again -> watchlist persists from PostgreSQL
    logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200
    csrf2 = _login_existing(client, "wl_owner@example.com")
    listed = client.get("/api/v1/watchlist")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert len(items) == 2
    assert {i["ticker"] for i in items} == {"RELIANCE", "INFY"}

    # 7. Remove stock cleanly
    del_res = client.delete(
        f"/api/v1/watchlist/{infy_item['stock_id']}",
        headers={"X-CSRF-Token": csrf2},
    )
    assert del_res.status_code == 200
    assert del_res.json()["removed"] is True

    listed_after = client.get("/api/v1/watchlist").json()["items"]
    assert len(listed_after) == 1
    assert listed_after[0]["ticker"] == "RELIANCE"


def test_watchlist_cross_user_isolation():
    client_a = TestClient(app, headers={"Origin": "http://testserver"})
    client_b = TestClient(app, headers={"Origin": "http://testserver"})

    csrf_a = _register_and_login(client_a, "wl_user_a@example.com", "Watchlist User A")
    csrf_b = _register_and_login(client_b, "wl_user_b@example.com", "Watchlist User B")

    with SessionLocal() as db:
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        assert tcs is not None
        tcs_id = tcs.id

    add_a = client_a.post(
        "/api/v1/watchlist",
        json={"stock_id": tcs_id},
        headers={"X-CSRF-Token": csrf_a},
    )
    assert add_a.status_code == 200

    # User B sees empty watchlist and cannot remove User A's entry
    assert client_b.get("/api/v1/watchlist").json()["total_items"] == 0
    del_b = client_b.delete(
        f"/api/v1/watchlist/{tcs_id}",
        headers={"X-CSRF-Token": csrf_b},
    )
    assert del_b.status_code == 200
    assert del_b.json()["removed"] is False

    # User A's row remains untouched
    assert client_a.get("/api/v1/watchlist").json()["total_items"] == 1


def test_legacy_incomplete_workflow_metadata_serializes_cleanly():
    client = TestClient(app, headers={"Origin": "http://testserver"})
    _register_and_login(client, "wf_legacy@example.com", "Legacy Workflow Viewer")

    now = datetime.datetime.now(datetime.timezone.utc)
    with SessionLocal() as db:
        user = db.query(models.User).filter(models.User.email == "wf_legacy@example.com").first()
        reliance = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        legacy_wf = models.WorkflowExecution(
            workflow_id="wf-legacy-minimal-test",
            user_id=user.id,
            stock_id=reliance.id,
            analysis_period="1y",
            force_refresh=False,
            execution_status="COMPLETED",
            node_statuses={"fundamental": {"status": "COMPLETED"}},
            agent_execution_statuses={"FUNDAMENTAL": {"status": "COMPLETED"}},
            errors=[],
            warnings=[],
            data_coverage_limitations={},
            detected_conflicts=[],
            consolidated_report={
                "report_schema_version": "1.0",
                "company_and_context": {"ticker": "RELIANCE", "company_name": reliance.name},
                "executive_summary": {"narrative": "Legacy snapshot summary."},
                "fundamental_analysis": {"verdict": "NEUTRAL"},
                "technical_analysis": {"bias": "NEUTRAL"},
                "news_and_sentiment_analysis": {"overall_sentiment": "NEUTRAL"},
                "risk_assessment": {"risk_level": "MODERATE", "risk_score": 40},
                "cross_agent_findings": {"conflicts_detected": 0},
                "research_conclusion": {"narrative": "Legacy conclusion."},
                "evidence_and_limitations": {"source_references": [], "methodological_limitations": []},
            },
            is_report_persisted=True,
            ai_available=False,
            started_at=now,
            completed_at=now,
        )
        db.add(legacy_wf)
        db.commit()

    res = client.get("/api/v1/research/workflows/wf-legacy-minimal-test")
    assert res.status_code == 200, res.text
    payload = res.json()
    assert payload["workflow_id"] == "wf-legacy-minimal-test"
    assert payload["execution_status"] == "COMPLETED"
    assert payload["is_report_persisted"] is True
    assert payload["workflow_input_snapshot_id"] is None
