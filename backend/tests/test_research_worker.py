from app.models import Market, Period, ResearchTask, TaskStatus, User
from app.services import research_worker


def test_worker_fails_a_task_after_repeated_graph_errors(app_settings, seeded, monkeypatch):
    user = User(email="worker@example.com", password_hash="x")
    seeded.add(user)
    seeded.commit()
    task = ResearchTask(
        user_id=user.id,
        ticker="AAPL",
        market=Market.US,
        requested_period=Period.Y1,
        provider_mode="recorded",
    )
    seeded.add(task)
    seeded.commit()

    worker = research_worker.ResearchWorker(app_settings)

    def fail(_state):
        raise RuntimeError("boom")

    monkeypatch.setattr(worker, "invoke", fail)
    for _ in range(research_worker.MAX_RECOVERY_ATTEMPTS):
        worker.drain()

    seeded.refresh(task)
    assert task.status == TaskStatus.FAILED
    assert task.recovery_attempts == research_worker.MAX_RECOVERY_ATTEMPTS
    assert task.completed_at is not None
    assert "RuntimeError" in (task.error_message or "")
