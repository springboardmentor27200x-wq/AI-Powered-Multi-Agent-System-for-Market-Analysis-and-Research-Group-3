"""HTTP-level tests for the Milestone 2 endpoints (auth, ownership, validation, round trip)."""
import mongomock
import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.deps import get_market_service, get_news_provider
from app.main import app
from app.models import ensure_indexes
from app.services.market_data import MarketDataService
from tests.conftest import register
from tests.fakes import AnalysisFakeProvider, FakeNewsProvider


@pytest.fixture
def aclient():
    db = mongomock.MongoClient(tz_aware=True)["analysis_api_test"]
    ensure_indexes(db)
    svc = MarketDataService(AnalysisFakeProvider(), cache_ttl=60)
    news = FakeNewsProvider()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_market_service] = lambda: svc
    app.dependency_overrides[get_news_provider] = lambda: news
    yield TestClient(app)
    app.dependency_overrides.clear()


def new_task(client, auth, ticker="BIG", period="1y"):
    r = client.post("/api/tasks", json={"ticker": ticker, "market": "NSE", "period": period}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["task_id"]


def test_requires_authentication(aclient):
    assert aclient.post("/api/tasks/abc/agents/run-all").status_code == 401
    assert aclient.get("/api/tasks/abc/agents").status_code == 401


def test_run_all_round_trip(aclient):
    auth = register(aclient)
    tid = new_task(aclient, auth)
    r = aclient.post(f"/api/tasks/{tid}/agents/run-all", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "analyzed" and set(body["results"]) == {"technical", "fundamental", "news", "risk"}
    tech = body["results"]["technical"]
    assert tech["status"] == "success" and len(tech["artifacts"]["chart_data"]["dates"]) == 250
    assert all(s["url"] and s["published_at"] for s in body["results"]["news"]["sources"])

    stored = aclient.get(f"/api/tasks/{tid}/agents", headers=auth).json()
    assert {s["agent_name"] for s in stored} == {"technical", "fundamental", "news", "risk"}
    task = aclient.get(f"/api/tasks/{tid}", headers=auth).json()
    assert task["status"] == "analyzed" and any(s["source_type"] == "news" for s in task["sources"])


def test_run_single_agent_and_reject_unknown_agent(aclient):
    auth = register(aclient)
    tid = new_task(aclient, auth)
    r = aclient.post(f"/api/tasks/{tid}/agents/technical", headers=auth)
    assert r.status_code == 200 and r.json()["agent_name"] == "technical"
    assert aclient.post(f"/api/tasks/{tid}/agents/astrology", headers=auth).status_code == 422


def test_other_users_tasks_are_invisible(aclient):
    owner = register(aclient, "owner@example.com")
    other = register(aclient, "other@example.com")
    tid = new_task(aclient, owner)
    assert aclient.post(f"/api/tasks/{tid}/agents/run-all", headers=other).status_code == 404
    assert aclient.get(f"/api/tasks/{tid}/agents", headers=other).status_code == 404
    assert aclient.post("/api/tasks/not-an-id/agents/run-all", headers=owner).status_code == 404


def test_peer_limit_is_enforced(aclient):
    auth = register(aclient)
    tid = new_task(aclient, auth)
    r = aclient.post(f"/api/tasks/{tid}/agents/run-all", params={"peers": "A,B,C,D,E"}, headers=auth)
    assert r.status_code == 422
