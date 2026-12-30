from tests.conftest import register


def test_health_is_public(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] == "up"


def test_search(client, auth):
    r = client.get("/api/stocks/search", params={"q": "tcs", "market": "NSE"}, headers=auth)
    assert r.status_code == 200
    assert r.json()[0]["symbol"] == "TCS.NS" and r.json()[0]["market"] == "NSE"


def test_search_requires_query(client, auth):
    assert client.get("/api/stocks/search", headers=auth).status_code == 422


def test_history_ok(client, auth):
    r = client.get("/api/stocks/TCS/history", params={"market": "NSE", "period": "3mo"}, headers=auth)
    body = r.json()
    assert r.status_code == 200
    assert body["ticker"] == "TCS.NS" and body["currency"] == "INR"
    assert len(body["bars"]) == 30
    assert body["validation"]["usable"] is True
    assert len(body["source"]["content_hash"]) == 64
    assert body["source"]["retrieved_at"]


def test_history_rejects_bad_period(client, auth):
    assert client.get("/api/stocks/TCS/history", params={"period": "10y"}, headers=auth).status_code == 422


def test_history_rejects_bad_ticker(client, auth):
    assert client.get("/api/stocks/bad%20sym/history", headers=auth).status_code == 422


def test_history_unknown_symbol_404(client, auth):
    assert client.get("/api/stocks/NOPE/history", headers=auth).status_code == 404


def test_history_provider_down_502(client, auth):
    assert client.get("/api/stocks/DOWN/history", headers=auth).status_code == 502


def test_history_is_cached(client, auth, provider):
    client.get("/api/stocks/TCS/history", headers=auth)
    client.get("/api/stocks/TCS/history", headers=auth)
    assert provider.history_calls == 1


def test_profile(client, auth):
    assert client.get("/api/stocks/TCS/profile", headers=auth).json()["name"] == "Test Co"
    assert client.get("/api/stocks/NOPE/profile", headers=auth).status_code == 404


def test_task_lifecycle_persists_source(client, auth):
    r = client.post("/api/tasks", json={"ticker": "tcs", "market": "NSE", "period": "1y"}, headers=auth)
    assert r.status_code == 201
    task = r.json()
    assert task["status"] == "data_collected" and task["ticker"] == "TCS.NS"
    assert task["sources"][0]["source_type"] == "market_data"
    assert len(task["sources"][0]["content_hash"]) == 64

    assert client.get(f"/api/tasks/{task['task_id']}", headers=auth).json()["ticker"] == "TCS.NS"
    listed = client.get("/api/tasks", headers=auth).json()
    assert len(listed) == 1 and len(listed[0]["sources"]) == 1
    assert client.get("/api/tasks/999", headers=auth).status_code == 404
    assert client.get("/api/tasks/64b64b64b64b64b64b64b64b", headers=auth).status_code == 404


def test_task_for_unknown_symbol_creates_nothing(client, auth):
    r = client.post("/api/tasks", json={"ticker": "NOPE", "market": "NSE", "period": "1y"}, headers=auth)
    assert r.status_code == 404
    assert client.get("/api/tasks", headers=auth).json() == []


def test_tasks_are_private_to_each_user(client, auth):
    other = register(client, "b@example.com")
    task = client.post("/api/tasks", json={"ticker": "TCS", "market": "NSE", "period": "1y"},
                       headers=auth).json()
    assert client.get("/api/tasks", headers=other).json() == []
    assert client.get(f"/api/tasks/{task['task_id']}", headers=other).status_code == 404
    assert len(client.get("/api/tasks", headers=auth).json()) == 1
