"""Tests for Watchlist CRUD, DB-backed Admin dashboard RPC endpoints, telemetry, and evaluation checks."""

from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app
from app.routers.auth import verify_jwt
from app.services.telemetry import compute_report_completeness, estimate_cost_usd, get_telemetry_summary, record_workflow_run

client = TestClient(app)


def test_watchlist_routes_require_auth_and_crud_flow():
    assert client.get("/api/watchlist").status_code in (401, 403)
    assert client.post("/api/watchlist", json={"ticker_symbol": "INFY"}).status_code in (401, 403)

    app.dependency_overrides[verify_jwt] = lambda: {"sub": "user-7", "email": "user@example.com", "_raw_token": "tok"}
    try:
        with (
            patch("app.routers.watchlist.list_saved_stocks", return_value=[{"ticker_symbol": "INFY", "company_name": "Infosys Limited"}]),
            patch("app.routers.watchlist.add_saved_stock", return_value={"id": "wl-1", "ticker_symbol": "INFY", "company_name": "Infosys Limited"}),
            patch("app.routers.watchlist.remove_saved_stock", return_value=True),
        ):
            r_list = client.get("/api/watchlist")
            assert r_list.status_code == 200
            assert r_list.json()["items"][0]["ticker_symbol"] == "INFY"

            r_add = client.post("/api/watchlist", json={"ticker_symbol": "INFY"})
            assert r_add.status_code == 201
            assert r_add.json()["item"]["ticker_symbol"] == "INFY"

            r_del = client.delete("/api/watchlist/INFY")
            assert r_del.status_code == 200
            assert r_del.json()["removed"] == "INFY"
    finally:
        app.dependency_overrides.pop(verify_jwt, None)


def test_admin_session_login_overview_and_user_detail():
    assert client.get("/api/admin/overview").status_code in (401, 403)
    assert client.get("/api/admin/users/00000000-0000-0000-0000-000000000001").status_code in (401, 403)

    with patch("app.routers.admin._rpc_post", return_value=(200, None)):
        r_bad = client.post("/api/admin/login", json={"password": "wrong-password"})
        assert r_bad.status_code == 401

    fake_overview = {
        "total_users": 2,
        "total_tasks": 5,
        "completed_tasks": 5,
        "failed_tasks": 0,
        "total_reports": 5,
        "total_saved_stocks": 3,
        "total_sources": 40,
        "avg_run_ms": 12400,
        "top_tickers": [{"ticker_symbol": "INFY", "count": 3}],
        "recommendations": {"BUY": 3, "HOLD": 2},
        "users": [{"id": "00000000-0000-0000-0000-000000000001", "name": "demo", "email": "demo@example.com", "task_count": 3, "saved_count": 2}],
    }
    fake_detail = {
        "user": {"id": "00000000-0000-0000-0000-000000000001", "name": "demo", "email": "demo@example.com", "preferred_market": "NSE"},
        "saved_stocks": [{"ticker_symbol": "INFY", "company_name": "Infosys Limited"}],
        "tasks": [{"id": "t1", "ticker_symbol": "INFY", "requested_period": "3mo", "status": "completed", "recommendation": "BUY", "source_count": 8, "agents": []}],
    }

    def fake_rpc(fn_name, _payload):
        if fn_name == "admin_create_session":
            return 200, "sess-token-123"
        if fn_name == "admin_get_overview":
            return 200, fake_overview
        if fn_name == "admin_get_user_detail":
            return 200, fake_detail
        if fn_name == "admin_delete_session":
            return 200, True
        return 404, {}

    with patch("app.routers.admin._rpc_post", side_effect=fake_rpc):
        r_ok = client.post("/api/admin/login", json={"password": "stocksage-admin"})
        assert r_ok.status_code == 200
        tok = r_ok.json()["admin_token"]
        hdr = {"Authorization": f"Bearer {tok}"}

        r_over = client.get("/api/admin/overview", headers=hdr)
        assert r_over.status_code == 200
        body = r_over.json()
        assert body["total_users"] == 2
        assert body["users"][0]["name"] == "demo"
        assert "telemetry" in body

        r_bad_id = client.get("/api/admin/users/not-a-uuid", headers=hdr)
        assert r_bad_id.status_code == 400

        r_user = client.get("/api/admin/users/00000000-0000-0000-0000-000000000001", headers=hdr)
        assert r_user.status_code == 200
        assert r_user.json()["tasks"][0]["ticker_symbol"] == "INFY"

        r_out = client.post("/api/admin/logout", headers=hdr)
        assert r_out.status_code == 200


def test_admin_expired_session_returns_401():
    with patch("app.routers.admin._rpc_post", return_value=(400, {"code": "42501", "message": "Invalid or expired admin session"})):
        r = client.get("/api/admin/overview", headers={"Authorization": "Bearer expired"})
        assert r.status_code == 401


def test_telemetry_and_report_completeness():
    md = "\n".join([
        "### Advisory Verdict & Thesis",
        "- **Stance:** BUY",
        "### Factual Baseline vs. AI Interpretation",
        "- Price 1200",
        "### Cross-Agent Conflicts & Watchpoints",
        "- Watch SMA-20",
        "### Key Catalysts & Supporting Sources",
        "- [Deal](https://example.com)",
        "### Data Limitations",
        "- 3mo window",
    ])
    comp = compute_report_completeness(md)
    assert comp["score_pct"] == 100.0
    assert estimate_cost_usd(10000, 2000) > 0

    record_workflow_run(
        symbol="INFY",
        period="3mo",
        total_ms=1450,
        agent_outputs={
            "fundamental": {"status": "success"},
            "technical": {"status": "success"},
            "news": {"status": "success"},
            "risk": {"status": "success"},
        },
        report={"status": "success", "recommendation": "BUY", "report_markdown": md},
        retries={"fundamental": 0},
        source_count=8,
        token_usage={"input_tokens": 5000, "output_tokens": 1200, "total_tokens": 6200},
    )
    summary = get_telemetry_summary()
    assert summary["total_runs"] >= 1
    assert summary["avg_report_completeness_pct"] > 0
