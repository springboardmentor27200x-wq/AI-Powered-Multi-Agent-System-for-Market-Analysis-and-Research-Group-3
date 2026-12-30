"""HTTP-level tests for the supervised research endpoints (auth, ownership, lifecycle, report download).
Starlette's TestClient runs background tasks before returning, so a POST /research is complete when it returns."""
from datetime import datetime, timedelta, timezone

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.deps import get_llm, get_market_service, get_news_provider
from app.main import app
from app.models import RESEARCH_TASKS, ensure_indexes
from app.services.market_data import MarketDataService
from tests.conftest import register
from tests.fakes import AnalysisFakeProvider, FakeLLM, FakeNewsProvider


@pytest.fixture
def rclient():
    db = mongomock.MongoClient(tz_aware=True)["research_api_test"]
    ensure_indexes(db)
    svc = MarketDataService(AnalysisFakeProvider(), cache_ttl=60)
    news = FakeNewsProvider()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_market_service] = lambda: svc
    app.dependency_overrides[get_news_provider] = lambda: news
    app.dependency_overrides[get_llm] = lambda: None
    client = TestClient(app)
    client.db = db
    yield client
    app.dependency_overrides.clear()


def new_task(client, auth, ticker="BIG"):
    r = client.post("/api/tasks", json={"ticker": ticker, "market": "NSE", "period": "1y"}, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()["task_id"]


def test_requires_authentication(rclient):
    assert rclient.post("/api/tasks/abc/research", json={}).status_code == 401
    assert rclient.get("/api/tasks/abc/progress").status_code == 401
    assert rclient.get("/api/tasks/abc/report").status_code == 401
    assert rclient.get("/api/research/capabilities").status_code == 401


def test_research_lifecycle_progress_report_and_download(rclient):
    auth = register(rclient)
    tid = new_task(rclient, auth)
    assert rclient.get(f"/api/tasks/{tid}/progress", headers=auth).json() == {"state": "idle"}
    assert rclient.get(f"/api/tasks/{tid}/report", headers=auth).status_code == 404

    started = rclient.post(f"/api/tasks/{tid}/research", json={}, headers=auth)
    assert started.status_code == 202 and started.json()["state"] == "running"

    progress = rclient.get(f"/api/tasks/{tid}/progress", headers=auth).json()
    assert progress["state"] == "completed" and progress["report_ready"] is True
    assert all(progress["agents"][a]["state"] == "done" for a in ("technical", "fundamental", "news", "risk"))
    assert progress["plan"] == ["technical", "fundamental", "news", "risk"] and progress["events"]

    report = rclient.get(f"/api/tasks/{tid}/report", headers=auth).json()["report"]
    assert report["completeness"]["score"] == 1.0 and len(report["sections"]) == 4 and report["sources"]

    md = rclient.get(f"/api/tasks/{tid}/report", params={"format": "markdown"}, headers=auth)
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert "attachment" in md.headers["content-disposition"] and "## Executive summary" in md.text
    assert rclient.get(f"/api/tasks/{tid}/report", params={"format": "pdf"}, headers=auth).status_code == 422

    task = rclient.get(f"/api/tasks/{tid}", headers=auth).json()
    assert task["status"] == "completed" and task["completed_at"] is not None


def test_question_narrows_the_plan(rclient):
    auth = register(rclient)
    tid = new_task(rclient, auth)
    rclient.post(f"/api/tasks/{tid}/research", json={"question": "how risky is the volatility?"}, headers=auth)
    progress = rclient.get(f"/api/tasks/{tid}/progress", headers=auth).json()
    assert progress["plan"] == ["risk"] or progress["plan"][-1] == "risk"
    assert progress["agents"]["news"]["state"] == "skipped" or progress["agents"]["news"]["state"] == "done"


def test_a_running_workflow_cannot_be_started_twice_but_a_stale_one_can(rclient):
    auth = register(rclient)
    tid = new_task(rclient, auth)
    from bson import ObjectId
    now = datetime.now(timezone.utc)
    rclient.db[RESEARCH_TASKS].update_one({"_id": ObjectId(tid)}, {"$set": {"workflow": {"state": "running", "started_at": now.isoformat()}}})
    assert rclient.post(f"/api/tasks/{tid}/research", json={}, headers=auth).status_code == 409
    old = (now - timedelta(hours=1)).isoformat()
    rclient.db[RESEARCH_TASKS].update_one({"_id": ObjectId(tid)}, {"$set": {"workflow": {"state": "running", "started_at": old}}})
    assert rclient.post(f"/api/tasks/{tid}/research", json={}, headers=auth).status_code == 202


def test_input_limits_and_ownership(rclient):
    owner, other = register(rclient, "owner@example.com"), register(rclient, "other@example.com")
    tid = new_task(rclient, owner)
    assert rclient.post(f"/api/tasks/{tid}/research", json={"question": "x" * 301}, headers=owner).status_code == 422
    assert rclient.post(f"/api/tasks/{tid}/research", json={"peers": "A,B,C,D,E"}, headers=owner).status_code == 422
    for call in (lambda h: rclient.post(f"/api/tasks/{tid}/research", json={}, headers=h),
                 lambda h: rclient.get(f"/api/tasks/{tid}/progress", headers=h),
                 lambda h: rclient.get(f"/api/tasks/{tid}/report", headers=h)):
        assert call(other).status_code == 404
    assert rclient.post("/api/tasks/not-an-id/research", json={}, headers=owner).status_code == 404


def test_capabilities_reflect_the_configured_llm(rclient):
    auth = register(rclient)
    assert rclient.get("/api/research/capabilities", headers=auth).json() == {"llm_enabled": False, "llm_model": None, "max_retries": 2}
    app.dependency_overrides[get_llm] = lambda: FakeLLM()
    caps = rclient.get("/api/research/capabilities", headers=auth).json()
    assert caps["llm_enabled"] is True and caps["llm_model"] == "fake-model"
