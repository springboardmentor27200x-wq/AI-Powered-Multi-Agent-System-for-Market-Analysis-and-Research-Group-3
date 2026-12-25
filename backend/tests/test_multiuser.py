"""Concurrent admission, provider isolation and shared limits on real test sessions."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from sqlalchemy import select

from app.db import get_sessionmaker
from app.errors import AppError
from app.models import (
    AgentResult,
    Market,
    RateLimitWindow,
    ResearchReport,
    ResearchTask,
    SourceDocument,
    SourceType,
    TaskStatus,
    User,
    utcnow,
)
from app.services import rate_limit
from app.services.research_worker import ResearchWorker
from tests.conftest import instrument_id, register


def test_shared_limit_is_atomic_and_resets_after_expiry(app_settings, monkeypatch):
    def reserve(_):
        with get_sessionmaker()() as db:
            try:
                rate_limit.reserve(db, "same-user", 3, 60, "Too many calls.")
                db.commit()
                return True
            except AppError as exc:
                assert exc.status_code == 429
                assert 0 < int(exc.headers["Retry-After"]) <= 60
                return False

    with ThreadPoolExecutor(max_workers=6) as pool:
        assert sum(pool.map(reserve, range(12))) == 3
    future = utcnow() + timedelta(minutes=2)
    monkeypatch.setattr(rate_limit, "utcnow", lambda: future)
    assert reserve(None)
    with get_sessionmaker()() as db:
        assert db.scalar(select(RateLimitWindow.requests)) == 1
        future += timedelta(minutes=2)
        rate_limit.purge_expired(db)
        assert not db.scalar(select(RateLimitWindow))


def test_registration_and_login_ip_limits_survive_restart(app, app_settings, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(app_settings, "registrations_per_hour", 1)
    monkeypatch.setattr(app_settings, "login_requests_per_minute", 1)
    with TestClient(app) as client:
        email, password, _ = register(client)
        login = {"email": email, "password": password}
        assert client.post("/api/auth/login", json=login).status_code == 200

    with TestClient(app) as client:
        payload = {"email": "new@example.com", "password": password}
        for path in ("register", "login"):
            response = client.post(f"/api/auth/{path}", json=payload)
            assert response.status_code == 429
            assert int(response.headers["Retry-After"]) >= 1


def test_duplicate_and_overloaded_queue(client, seeded, app_settings, monkeypatch):
    # Keep tasks pending so a completed task cannot legitimately create a new report.
    monkeypatch.setattr(ResearchWorker, "drain", lambda self: None)
    monkeypatch.setattr(app_settings, "research_user_limit", 1)
    monkeypatch.setattr(app_settings, "research_queue_limit", 1)
    monkeypatch.setattr(app_settings, "reports_per_hour", 1)
    register(client)
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    body = {"instrument_id": iid, "question": "  Recent news?  "}

    def submit(_):
        response = client.post("/api/research", json=body)
        assert response.status_code == 202
        return response.json()["task_id"]

    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = set(pool.map(submit, range(8)))
    assert len(ids) == 1
    assert seeded.query(ResearchTask).count() == 1
    assert seeded.query(AgentResult).count() == 2

    def rejected(code):
        response = client.post("/api/research", json={**body, "period": "5Y"})
        assert response.status_code == 429
        assert response.json()["error"]["code"] == code
        assert int(response.headers["Retry-After"]) > 0

    rejected("active_report_limit")
    task = seeded.get(ResearchTask, ids.pop())
    task.status = TaskStatus.COMPLETED
    seeded.commit()
    rejected("report_rate_limit")
    task.status = TaskStatus.RUNNING
    seeded.commit()
    register(client)
    rejected("queue_full")
    task.status = TaskStatus.COMPLETED
    seeded.commit()
    assert submit(None) != task.id


def test_live_routes_ignore_recorded_reports_and_fallbacks(
    auth_client, seeded, app_settings, monkeypatch
):
    monkeypatch.setattr(app_settings, "provider_mode", "live")
    owner = seeded.scalar(select(User))
    for mode in ("recorded", "live"):
        task = ResearchTask(
            user_id=owner.id,
            ticker="AAPL",
            market=Market.US,
            provider_mode=mode,
            status=TaskStatus.COMPLETED,
        )
        seeded.add(task)
        seeded.flush()
        if mode == "live":
            seeded.add(
                SourceDocument(
                    task_id=task.id,
                    source_type=SourceType.MARKET_DATA,
                    title="recorded daily adjusted closes for AAPL",
                    source_url="https://example.com",
                )
            )
        report = ResearchReport(task_id=task.id, report_content="{}")
        seeded.add(report)
        seeded.commit()
        assert auth_client.get(f"/api/research/{task.id}").status_code == 404
        assert auth_client.get(f"/api/reports/{report.id}").status_code == 404
    assert auth_client.get("/api/reports").json()["items"] == []


def test_live_recovery_skips_old_recorded_checkpoints(app_settings, seeded):
    owner = User(email="checkpoint@example.com", password_hash="x")
    seeded.add(owner)
    seeded.flush()
    for mode, output in (
        ("recorded", None),
        ("live", {"prices": {"source": "recorded"}}),
        ("live", {"result": {"sources": [{"title": "recorded daily adjusted closes for AAPL"}]}}),
        ("live", {"prices": {"source": "yfinance"}}),
    ):
        task = ResearchTask(user_id=owner.id, ticker="AAPL", market=Market.US, provider_mode=mode)
        seeded.add(task)
        seeded.flush()
        seeded.add(AgentResult(task_id=task.id, agent_name="technical", output_json=output))
    seeded.commit()
    worker = ResearchWorker(app_settings.model_copy(update={"provider_mode": "live"}))
    invoked = []
    worker.invoke = invoked.append
    worker.drain()
    assert invoked == [{"task_id": task.id}]


def test_market_and_brief_budgets_are_separate_per_user(client, seeded, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "market_requests_per_minute", 1)
    monkeypatch.setattr(app_settings, "briefs_per_minute", 1)
    base = f"/api/instruments/{instrument_id(seeded, 'AAPL', 'NASDAQ')}"
    for _ in range(2):
        register(client)
        assert client.get(base + "/indicators").status_code == 200
        assert client.get(base + "/indicators?refresh=true").status_code == 429
        assert client.post(base + "/research").status_code == 200
        assert client.post(base + "/research").status_code == 429


def test_parallel_registration_returns_conflict(client, monkeypatch):
    from threading import Barrier

    from app.services import auth_service

    barrier = Barrier(2, timeout=5)
    hash_password = auth_service.hash_password

    def synchronized_hash(password):
        barrier.wait()
        return hash_password(password)

    monkeypatch.setattr(auth_service, "hash_password", synchronized_hash)
    payload = {"email": "same@example.com", "password": "correcthorse1"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = pool.map(lambda _: client.post("/api/auth/register", json=payload), range(2))
        assert sorted(response.status_code for response in responses) == [201, 409]
