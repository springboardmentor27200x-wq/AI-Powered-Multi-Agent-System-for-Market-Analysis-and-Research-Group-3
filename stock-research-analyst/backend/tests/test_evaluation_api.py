"""HTTP-level tests for the evaluation endpoints, and one true end-to-end test: register, run the
supervised workflow through the real API, then confirm the evaluation summary reflects it."""
import mongomock
import pytest
from fastapi.testclient import TestClient

from app.database import get_db
from app.deps import get_llm, get_market_service, get_news_provider
from app.main import app
from app.models import ensure_indexes
from app.services.market_data import MarketDataService
from tests.conftest import register
from tests.fakes import AnalysisFakeProvider, FakeNewsProvider


@pytest.fixture
def eclient():
    db = mongomock.MongoClient(tz_aware=True)["evaluation_api_test"]
    ensure_indexes(db)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_market_service] = lambda: MarketDataService(AnalysisFakeProvider(), cache_ttl=60)
    app.dependency_overrides[get_news_provider] = lambda: FakeNewsProvider()
    app.dependency_overrides[get_llm] = lambda: None
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()


def test_requires_authentication(eclient):
    assert eclient.get("/api/evaluation/calculations").status_code == 401
    assert eclient.get("/api/evaluation/summary").status_code == 401


def test_calculations_endpoint_needs_no_prior_research(eclient):
    auth = register(eclient)
    body = eclient.get("/api/evaluation/calculations", headers=auth).json()
    assert body["summary"] == {"total": 17, "passed": 17, "failed": 0, "pass_rate": 1.0}


def test_summary_is_empty_for_a_brand_new_user(eclient):
    auth = register(eclient)
    body = eclient.get("/api/evaluation/summary", headers=auth).json()
    assert body["scope"]["tasks_considered"] == 0 and body["workflow_reliability"]["total"] == 0


def test_summary_limit_is_bounded(eclient):
    auth = register(eclient)
    assert eclient.get("/api/evaluation/summary", params={"limit": 0}, headers=auth).status_code == 422
    assert eclient.get("/api/evaluation/summary", params={"limit": 500}, headers=auth).status_code == 422
    assert eclient.get("/api/evaluation/summary", params={"limit": 5}, headers=auth).status_code == 200


def test_end_to_end_run_then_evaluate(eclient):
    """The full user journey: sign up, create a task, run the supervised research through the real HTTP
    API, then confirm /api/evaluation/summary reflects exactly that one completed run."""
    auth = register(eclient)
    r = eclient.post("/api/tasks", json={"ticker": "BIG", "market": "NSE", "period": "1y"}, headers=auth)
    tid = r.json()["task_id"]

    started = eclient.post(f"/api/tasks/{tid}/research", json={}, headers=auth)
    assert started.status_code == 202

    report = eclient.get(f"/api/tasks/{tid}/report", headers=auth).json()["report"]
    assert report["completeness"]["score"] == 1.0

    summary = eclient.get("/api/evaluation/summary", headers=auth).json()
    assert summary["scope"]["tasks_considered"] == 1
    assert summary["agent_completion"]["overall_completion_rate"] == 1.0
    assert summary["workflow_reliability"] == {"completed": 1, "completed_with_gaps": 0, "failed": 0, "total": 1, "failure_rate": 0.0}
    assert summary["response_time_ms"]["samples"] == 1 and summary["response_time_ms"]["avg_ms"] >= 0
    assert summary["report_quality"]["reports_evaluated"] == 1
    assert summary["report_quality"]["avg_completeness_score"] == 1.0
    assert summary["cost"]["pricing_configured"] is False       # no ANTHROPIC_API_KEY configured in this test


def test_evaluation_is_scoped_to_the_caller(eclient):
    owner, other = register(eclient, "owner@example.com"), register(eclient, "other@example.com")
    r = eclient.post("/api/tasks", json={"ticker": "BIG", "market": "NSE", "period": "1y"}, headers=owner)
    tid = r.json()["task_id"]
    eclient.post(f"/api/tasks/{tid}/research", json={}, headers=owner)
    assert eclient.get("/api/evaluation/summary", headers=owner).json()["scope"]["tasks_considered"] == 1
    assert eclient.get("/api/evaluation/summary", headers=other).json()["scope"]["tasks_considered"] == 0
