"""Regression tests for search & company selection single-record lifecycle and idempotency."""

import uuid
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db import models
from backend.app.services.data_service import data_service


def _count_user_searches(user_id: int, query_substring: str = None) -> int:
    db = SessionLocal()
    try:
        q = db.query(models.SearchHistory).filter(models.SearchHistory.user_id == user_id)
        if query_substring:
            q = q.filter(models.SearchHistory.search_query.ilike(f"%{query_substring}%"))
        return q.count()
    finally:
        db.close()


def _get_user_searches(user_id: int, query_substring: str = None):
    db = SessionLocal()
    try:
        q = db.query(models.SearchHistory).filter(models.SearchHistory.user_id == user_id)
        if query_substring:
            q = q.filter(models.SearchHistory.search_query.ilike(f"%{query_substring}%"))
        return q.order_by(models.SearchHistory.id.asc()).all()
    finally:
        db.close()


def test_infosys_single_search_select_retry_and_repeat_lifecycle(monkeypatch):
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *args, **kwargs: {})

    c = TestClient(app, headers={"Origin": "http://testserver"})
    email = f"infy_tester_{uuid.uuid4().hex[:6]}@test.local"
    pw = "InfosysLifecycle2026!"
    reg = c.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Infosys Tester",
            "email": email,
            "password": pw,
            "confirm_password": pw,
            "accepted_terms": True
        }
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]

    lgn = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert lgn.status_code == 200
    c.headers.update({"X-CSRF-Token": lgn.json()["csrf_token"]})

    assert _count_user_searches(user_id) == 0

    # Scenario 1: Search Infosys once -> exactly 1 FOUND record
    action_1 = str(uuid.uuid4())
    s1 = c.get(f"/api/v1/stocks/search?q=Infosys&search_action_id={action_1}")
    assert s1.status_code == 200
    s1_data = s1.json()
    assert s1_data["total_matches"] >= 1
    history_id_1 = s1_data["history_id"]
    assert history_id_1 is not None
    assert _count_user_searches(user_id, "Infosys") == 1

    # Scenario 10: Retry the exact same search action -> NO duplicate persistence
    s1_retry = c.get(f"/api/v1/stocks/search?q=Infosys&search_action_id={action_1}")
    assert s1_retry.status_code == 200
    assert s1_retry.json()["history_id"] == history_id_1
    assert _count_user_searches(user_id, "Infosys") == 1

    rows = _get_user_searches(user_id, "Infosys")
    assert rows[0].status == "FOUND"
    assert rows[0].stock_id is None
    assert rows[0].selected_at is None

    # Scenario 2: Select Infosys once -> updates existing record to SELECTED (count stays 1!)
    sel = c.post(
        f"/api/v1/stocks/select?ticker=INFY&exchange=NSE&bse_code=500209&history_id={history_id_1}&search_action_id={action_1}"
    )
    assert sel.status_code == 200
    infy_id = sel.json()["id"]
    assert _count_user_searches(user_id, "Infosys") == 1

    rows = _get_user_searches(user_id, "Infosys")
    assert rows[0].id == history_id_1
    assert rows[0].status == "SELECTED"
    assert rows[0].stock_id == infy_id
    assert rows[0].selected_at is not None

    # Scenario 6: Rapid duplicate selection call -> NO duplicate row created
    sel_dup = c.post(
        f"/api/v1/stocks/select?ticker=INFY&exchange=NSE&bse_code=500209&history_id={history_id_1}&search_action_id={action_1}"
    )
    assert sel_dup.status_code == 200
    assert _count_user_searches(user_id, "Infosys") == 1

    # Quick select / selection without search_action_id or history_id (e.g. session restore) -> NO artificial row
    sel_restore = c.post("/api/v1/stocks/select?ticker=INFY&exchange=NSE")
    assert sel_restore.status_code == 200
    assert _count_user_searches(user_id) == 1

    # Scenario 9: Logout and re-login restores company selection without creating search history
    csrf_old = c.headers["X-CSRF-Token"]
    out = c.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_old})
    assert out.status_code == 200

    lgn2 = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
    assert lgn2.status_code == 200
    assert lgn2.json()["user"]["last_selected_stock"]["ticker"] == "INFY"
    assert _count_user_searches(user_id) == 1

    # Scenario 7: Intentionally search Infosys again with new action ID -> preserves separate valid record
    action_2 = str(uuid.uuid4())
    s2 = c.get(f"/api/v1/stocks/search?q=Infosys&search_action_id={action_2}")
    assert s2.status_code == 200
    assert s2.json()["history_id"] != history_id_1
    assert _count_user_searches(user_id, "Infosys") == 2


def test_two_users_searching_infosys_independent_ownership(monkeypatch):
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *args, **kwargs: {})

    clients = []
    user_ids = []
    for idx in range(2):
        c = TestClient(app, headers={"Origin": "http://testserver"})
        email = f"infy_multi_{idx}_{uuid.uuid4().hex[:6]}@test.local"
        pw = "MultiUserInfosys2026!"
        reg = c.post(
            "/api/v1/auth/register",
            json={
                "full_name": f"Multi User {idx}",
                "email": email,
                "password": pw,
                "confirm_password": pw,
                "accepted_terms": True
            }
        )
        assert reg.status_code == 201
        user_ids.append(reg.json()["user"]["id"])
        lgn = c.post("/api/v1/auth/login", json={"email": email, "password": pw})
        c.headers.update({"X-CSRF-Token": lgn.json()["csrf_token"]})
        clients.append(c)

    # Both users search Infosys once
    act_a = str(uuid.uuid4())
    act_b = str(uuid.uuid4())
    res_a = clients[0].get(f"/api/v1/stocks/search?q=Infosys&search_action_id={act_a}")
    res_b = clients[1].get(f"/api/v1/stocks/search?q=Infosys&search_action_id={act_b}")
    assert res_a.status_code == 200
    assert res_b.status_code == 200
    assert res_a.json()["history_id"] != res_b.json()["history_id"]

    assert _count_user_searches(user_ids[0], "Infosys") == 1
    assert _count_user_searches(user_ids[1], "Infosys") == 1
