import uuid


def test_search_history_lifecycle_and_admin_visibility(auth_client, admin_client):
    session_id = str(uuid.uuid4())

    # 1. Record search as authenticated user
    res = auth_client.post(
        "/api/v1/search-history",
        json={
            "session_id": session_id,
            "search_query": "TCS",
            "exchange": "NSE",
            "result_count": 1,
            "status": "FOUND"
        }
    )
    assert res.status_code == 200
    data = res.json()
    assert data["search_query"] == "TCS"
    assert data["status"] == "FOUND"
    history_id = data["id"]

    # 2. Normal user cannot list raw search history endpoint
    user_get = auth_client.get("/api/v1/search-history")
    assert user_get.status_code == 403

    # 3. Admin can retrieve raw search history with user association
    admin_get = admin_client.get("/api/v1/search-history?company=TCS")
    assert admin_get.status_code == 200
    list_data = admin_get.json()
    assert list_data["total_count"] >= 1
    assert any(item["id"] == history_id for item in list_data["items"])

    # 4. Authenticated owner can delete own entry
    res_del = auth_client.delete(f"/api/v1/search-history/{history_id}")
    assert res_del.status_code == 200
    assert res_del.json()["status"] == "DELETED"


def test_search_history_cross_user_delete_blocked(auth_client, admin_client):
    res = auth_client.post(
        "/api/v1/search-history",
        json={
            "session_id": str(uuid.uuid4()),
            "search_query": "RELIANCE",
            "exchange": "NSE",
            "result_count": 1,
            "status": "FOUND"
        }
    )
    assert res.status_code == 200
    hid = res.json()["id"]

    # Admin user trying to delete normal user's item via normal delete route fails with 404
    del_attempt = admin_client.delete(f"/api/v1/search-history/{hid}")
    assert del_attempt.status_code == 404
