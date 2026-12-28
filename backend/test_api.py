from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_universe_requires_auth():
    res = client.get("/api/universe?q=TCS")
    assert res.status_code == 401


def test_db_schema_requires_auth():
    res = client.get("/api/db/schema")
    assert res.status_code == 401


def test_watchlist_requires_auth():
    res = client.get("/api/watchlist")
    assert res.status_code == 401


def test_research_requires_auth():
    res = client.post(
        "/api/research",
        json={"ticker": "TCS", "exchange": "NSE", "period": "1y"},
    )
    assert res.status_code in (401, 403, 422)