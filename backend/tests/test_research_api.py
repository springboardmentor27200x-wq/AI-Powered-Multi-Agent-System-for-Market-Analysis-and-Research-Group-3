from time import monotonic, sleep

import pytest

from tests.conftest import instrument_id, register


def _wait_task(client, task_id: int) -> dict:
    deadline = monotonic() + 15
    while monotonic() < deadline:
        response = client.get(f"/api/research/{task_id}")
        assert response.status_code == 200
        task = response.json()
        if task["status"] in ("completed", "failed"):
            return task
        sleep(0.03)
    pytest.fail(f"Task did not finish: {task}")


def test_task_progress_surfaces_skipped_sections_and_scope_note(
    auth_client, seeded, app_settings, monkeypatch
):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    iid = instrument_id(seeded, "AAPL", "NASDAQ")

    started = auth_client.post(
        "/api/research",
        json={"instrument_id": iid, "period": "1Y", "question": "What is the maximum drawdown?"},
    )
    assert started.status_code == 202
    task_id = started.json()["task_id"]

    progress = auth_client.get(f"/api/research/{task_id}")
    assert progress.status_code == 200
    initial = progress.json()
    assert initial["skipped_sections"] == ["fundamental", "technical", "news"]
    assert initial["scope_note"] is not None
    assert "risk" in initial["scope_note"]
    assert "fundamental, technical, news" in initial["scope_note"]

    done = _wait_task(auth_client, task_id)
    assert done["status"] == "completed"
    assert done["skipped_sections"] == ["fundamental", "technical", "news"]
    assert done["scope_note"] == initial["scope_note"]
    assert done["report_id"] is not None

    response = auth_client.get(f"/api/reports/{done['report_id']}").json()
    assert response["created_at"].endswith("Z")
    listed = auth_client.get("/api/reports").json()["items"][0]
    assert listed["created_at"] == response["created_at"]
    saved = response["content"]
    assert saved["synthesis_mode"] == "deterministic"
    assert saved["skipped_sections"] == ["fundamental", "technical", "news"]
    assert saved["scope_note"] == initial["scope_note"]


def test_task_progress_full_scope_has_empty_skipped_sections(
    auth_client, seeded, app_settings, monkeypatch
):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    iid = instrument_id(seeded, "AAPL", "NASDAQ")

    started = auth_client.post("/api/research", json={"instrument_id": iid, "period": "1Y"})
    assert started.status_code == 202
    task_id = started.json()["task_id"]

    done = _wait_task(auth_client, task_id)
    assert done["status"] == "completed"
    assert done["skipped_sections"] == []
    assert done["scope_note"] is None


def test_research_task_progress_auth_and_isolation(client, seeded):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    register(client, email="owner@example.com")
    started = client.post(
        "/api/research",
        json={"instrument_id": iid, "period": "1Y", "question": "What is the maximum drawdown?"},
    )
    assert started.status_code == 202
    task_id = started.json()["task_id"]
    _wait_task(client, task_id)

    register(client, email="other@example.com")
    assert client.get(f"/api/research/{task_id}").status_code == 404

    client.cookies.clear()
    assert client.get(f"/api/research/{task_id}").status_code == 401


def test_report_history_paginates_without_duplicates(client, seeded, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    register(client, email="history@example.com")

    def save():
        body = {"instrument_id": iid, "question": "Recent news?"}
        task = client.post("/api/research", json=body).json()
        return _wait_task(client, task["task_id"])["report_id"]

    oldest, latest = save(), save()
    page = client.get("/api/reports?limit=1").json()
    assert page["next_before_id"] == page["items"][0]["report_id"] == latest
    save()  # New reports must not push a duplicate into the next page.
    url = f"/api/reports?limit=1&before_id={latest}"
    page = client.get(url).json()
    assert page["next_before_id"] is None
    assert page["items"][0]["report_id"] == oldest
    register(client, email="other-history@example.com")
    assert client.get(url).json() == {"items": [], "next_before_id": None}
