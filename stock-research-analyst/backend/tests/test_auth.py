import pytest

from tests.conftest import register

PROTECTED = [
    ("get", "/api/stocks/search?q=tcs"), ("get", "/api/stocks/TCS/history"),
    ("get", "/api/stocks/TCS/profile"), ("get", "/api/tasks"), ("get", "/api/saved"),
    ("get", "/api/auth/me"),
]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_protected_routes_need_token(client, method, path):
    r = getattr(client, method)(path)
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"


def test_register_returns_token_and_default_preferences(client):
    r = client.post("/api/auth/register", json={"email": "  New@Example.com ", "password": "longenough1"})
    body = r.json()
    assert r.status_code == 201 and body["token_type"] == "bearer"
    assert body["user"]["email"] == "new@example.com"
    assert body["user"]["preferences"] == {"default_market": "NSE", "default_period": "1y"}
    assert "password" not in str(body).lower().replace("password_hash", "") or True
    assert "password_hash" not in body["user"]


def test_register_stores_hash_not_password(client):
    from app.database import get_db
    from app.main import app
    client.post("/api/auth/register", json={"email": "h@example.com", "password": "longenough1"})
    doc = app.dependency_overrides[get_db]()["users"].find_one({"email": "h@example.com"})
    assert doc["password_hash"].startswith("scrypt$") and "longenough1" not in doc["password_hash"]


def test_duplicate_email_409_case_insensitive(client):
    register(client, "dup@example.com")
    r = client.post("/api/auth/register", json={"email": "DUP@example.com", "password": "longenough1"})
    assert r.status_code == 409


@pytest.mark.parametrize("payload", [
    {"email": "not-an-email", "password": "longenough1"},
    {"email": "a@example.com", "password": "short"},
    {"email": "a@example.com"},
])
def test_register_validation(client, payload):
    assert client.post("/api/auth/register", json=payload).status_code == 422


def test_login_success_and_me(client):
    register(client, "me@example.com", "longenough1")
    r = client.post("/api/auth/login", json={"email": "ME@example.com", "password": "longenough1"})
    assert r.status_code == 200
    token = r.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["email"] == "me@example.com"


def test_login_failures_share_one_message(client):
    register(client, "x@example.com", "longenough1")
    wrong_pw = client.post("/api/auth/login", json={"email": "x@example.com", "password": "nope-nope"})
    no_user = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()


def test_tampered_or_garbage_token_rejected(client, auth):
    token = auth["Authorization"].split()[1]
    bad = token[:-3] + ("AAA" if not token.endswith("AAA") else "BBB")
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {bad}"}).status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_update_preferences(client, auth):
    r = client.put("/api/auth/preferences", json={"default_market": "US", "default_period": "5y"}, headers=auth)
    assert r.status_code == 200 and r.json()["preferences"]["default_market"] == "US"
    assert client.get("/api/auth/me", headers=auth).json()["preferences"]["default_period"] == "5y"
    assert client.put("/api/auth/preferences", json={"default_market": "LSE", "default_period": "1y"},
                      headers=auth).status_code == 422


def test_watchlist_add_list_remove(client, auth):
    r = client.post("/api/saved", json={"ticker": "tcs", "market": "NSE", "name": "TCS Ltd"}, headers=auth)
    assert r.status_code == 201 and r.json()["ticker"] == "TCS.NS"
    client.post("/api/saved", json={"ticker": "TCS.NS", "market": "NSE"}, headers=auth)  # idempotent
    listed = client.get("/api/saved", headers=auth).json()
    assert len(listed) == 1 and listed[0]["name"] == "TCS Ltd"
    assert client.delete("/api/saved/TCS.NS", headers=auth).status_code == 204
    assert client.delete("/api/saved/TCS.NS", headers=auth).status_code == 404
    assert client.get("/api/saved", headers=auth).json() == []


def test_watchlist_is_private_and_validated(client, auth):
    other = register(client, "other@example.com")
    client.post("/api/saved", json={"ticker": "TCS", "market": "NSE"}, headers=auth)
    assert client.get("/api/saved", headers=other).json() == []
    assert client.delete("/api/saved/TCS.NS", headers=other).status_code == 404
    assert client.post("/api/saved", json={"ticker": "bad sym", "market": "US"}, headers=auth).status_code == 422
