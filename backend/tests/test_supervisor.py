from io import StringIO
from threading import Barrier
from time import monotonic, sleep
from urllib.error import HTTPError

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select

from app.models import AgentResult, Instrument, ResearchReport, ResearchTask, SourceDocument, User
from app.schemas.reports import Interpretation, Narration
from app.services import reporting, supervisor
from tests.conftest import instrument_id, register


@pytest.fixture
def model(monkeypatch):
    def narrate(settings, evidence, limitations, *, question=None, record_usage=None):
        return Narration(
            interpretations=[
                Interpretation(
                    text="The available evidence suggests a mixed outlook.",
                    evidence_ids=[next(iter(evidence))],
                )
            ]
        )

    monkeypatch.setattr(reporting, "narrate", narrate)


def wait_task(client, task_id):
    deadline = monotonic() + 15
    while monotonic() < deadline:
        response = client.get(f"/api/research/{task_id}")
        assert response.status_code == 200
        task = response.json()
        if task["status"] in ("completed", "failed"):
            return task
        sleep(0.03)
    pytest.fail(f"Task did not finish: {task}")


def run(client, iid, **request):
    response = client.post("/api/research", json={"instrument_id": iid, "period": "1Y", **request})
    assert response.status_code == 202, response.text
    return wait_task(client, response.json()["task_id"])


@pytest.mark.parametrize(
    ("symbol", "exchange"), [("AAPL", "NASDAQ"), ("RELIANCE", "NSE"), ("MSFT", "NASDAQ")]
)
def test_saved_report(auth_client, seeded, model, symbol, exchange):
    task = run(auth_client, instrument_id(seeded, symbol, exchange))
    assert task["status"] == "completed", task
    listing = auth_client.get("/api/reports").json()["items"]
    assert any(item["report_id"] == task["report_id"] for item in listing)
    body = auth_client.get(f"/api/reports/{task['report_id']}").json()["content"]
    assert body["ticker"] == symbol and body["provider_mode"] == "recorded"
    assert all(a["attempts"] == 1 for a in task["agents"])
    evidence = list(body["evidence"].values())
    for item in evidence:
        assert all(body["sources"][str(s)]["retrieved_at"] for s in item["source_ids"])
    if symbol == "MSFT":
        assert body["limitations"]["fundamental"] and body["limitations"]["news"]
        assert body["quality"]["fundamental"] == "unavailable"
    else:
        article = next(e for e in evidence if e["section"] == "news" and e["kind"] == "fact")
        assert body["sources"][str(article["source_ids"][0])]["published_at"]
        metric = next(e for e in evidence if "revenue_growth =" in e["text"])
        assert "Synthetic" in body["sources"][str(metric["source_ids"][0])]["title"]
    if symbol == "RELIANCE":
        assert any(e["section"] == "conflicts" and len(e["source_ids"]) >= 2 for e in evidence)
    auth_client.cookies.clear()
    assert auth_client.get("/api/reports").status_code == 401
    assert auth_client.get(f"/api/reports/{task['report_id']}").status_code == 401
    register(auth_client)
    assert auth_client.get(f"/api/reports/{task['report_id']}").status_code == 404
    assert auth_client.get(f"/api/research/{task['task_id']}").status_code == 404


@pytest.mark.parametrize(
    ("question", "selected"),
    [
        ("What recent announcements discuss the financial situation?", ["news"]),
        ("What is the maximum drawdown?", ["risk"]),
        ("How are the company's finances?", ["fundamental", "technical"]),
        ("Compare revenue growth with headline sentiment", ["fundamental", "news"]),
        ("Compare revenue growth with volatility", ["fundamental", "risk"]),
    ],
)
def test_question_routes_only_selected_specialists(auth_client, seeded, model, question, selected):
    iid = instrument_id(seeded, "RELIANCE", "NSE")
    task = run(auth_client, iid, question=f"  {question}  ")

    assert task["status"] == "completed", task
    assert [agent["agent"] for agent in task["agents"]] == [*selected, "report"]
    assert all(agent["attempts"] == 1 for agent in task["agents"])
    report = auth_client.get(f"/api/reports/{task['report_id']}").json()["content"]
    assert report["question"] == question
    assert list(report["quality"]) == selected
    if selected == ["fundamental", "news"]:
        conflicts = [item for item in report["evidence"].values() if item["section"] == "conflicts"]
        assert len(conflicts) == 1 and len(conflicts[0]["source_ids"]) >= 2


def test_routing_retries_and_shared_prices(auth_client, seeded, model, monkeypatch, app_settings):
    monkeypatch.setattr(app_settings, "research_max_attempts", 2)
    barrier = Barrier(3, timeout=6)
    original = supervisor.analyze_node
    visits = []

    def analyze(name, db, *args):
        visits.append(name)
        if name in supervisor.SPECIALISTS[:3] and visits.count(name) == 1:
            barrier.wait()
        if name == "news":
            raise TimeoutError()
        if name == "risk":
            assert visits.count("news") == 2
        return original(name, db, *args)

    monkeypatch.setattr(supervisor, "analyze_node", analyze)
    task = run(auth_client, instrument_id(seeded, "AAPL", "NASDAQ"))
    assert task["status"] == "completed", task
    rows = {a["agent"]: a for a in task["agents"]}
    assert rows["news"]["status"] == "failed" and rows["news"]["quality"] == "unavailable"
    assert rows["news"]["attempts"] == 2 and rows["news"]["error"]
    assert rows["risk"]["quality"] != "unavailable" and visits.count("technical") == 1


@pytest.mark.parametrize(
    ("text", "ids"), [("Profit rose 999%.", [1]), ("Signals diverge.", [99999])]
)
def test_invalid_model_exhausts_budget(auth_client, seeded, monkeypatch, text, ids):
    monkeypatch.setattr(
        reporting,
        "narrate",
        lambda *args, **kwargs: Narration(
            interpretations=[Interpretation(text=text, evidence_ids=ids)]
        ),
    )
    task = run(auth_client, instrument_id(seeded, "AAPL", "NASDAQ"))
    assert task["status"] == "failed" and task["report_id"] is None
    assert task["agents"][-1]["attempts"] == 3 and task["error"]
    assert all(a["status"] == "completed" for a in task["agents"][:-1])
    hashes = seeded.scalars(select(SourceDocument.content_hash)).all()
    assert hashes and len(set(hashes)) == len(hashes)


@pytest.mark.parametrize("reason", ["rate limit", "output token limit", "timed out"])
def test_model_failure_messages_are_retryable(app_settings, monkeypatch, reason):
    def respond(*args, **kwargs):
        if reason == "rate limit":
            raise HTTPError("https://example.test", 429, "Too Many Requests", {}, None)
        if reason == "timed out":
            raise TimeoutError()
        return StringIO('{"candidates": [{"finishReason": "MAX_TOKENS"}]}')

    settings = app_settings.model_copy(update={"gemini_api_key": SecretStr("test-key")})
    monkeypatch.setattr(reporting, "urlopen", respond)
    with pytest.raises(reporting.ReportError, match=reason) as error:
        reporting.narrate(settings, {}, {})
    assert error.value.retryable


def test_no_evidence_skips_model_and_checks_request(auth_client, seeded):
    iid = instrument_id(seeded, "NVDA", "NASDAQ")
    task = run(auth_client, iid)
    assert task["status"] == "failed" and task["agents"][-1]["attempts"] == 0
    assert task["report_id"] is None
    assert auth_client.post("/api/research", json={"instrument_id": 999999}).status_code == 404
    assert (
        auth_client.post("/api/research", json={"instrument_id": iid, "period": "1D"}).status_code
        == 422
    )
    assert (
        auth_client.post("/api/research", json={"instrument_id": iid, "question": "x" * 301})
        .status_code == 422
    )
    auth_client.cookies.clear()
    assert auth_client.post("/api/research", json={"instrument_id": iid}).status_code == 401


@pytest.mark.parametrize("question", [None, "What do MACD and drawdown show?"])
def test_restart_continues_from_committed_snapshot(
    app, seeded, app_settings, model, monkeypatch, question
):
    with TestClient(app) as client:
        email, password, _ = register(client)
    user = seeded.scalar(select(User).where(User.email == email))
    listing = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    task = ResearchTask(
        user_id=user.id,
        instrument_id=listing.id,
        ticker=listing.symbol,
        market=listing.market,
        status="running",
        question=question,
        provider_mode="recorded",
    )
    seeded.add(task)
    seeded.flush()
    plan = supervisor.plan_research(question)
    seeded.add_all(AgentResult(task_id=task.id, agent_name=name) for name in plan)
    seeded.commit()
    supervisor.run_node("technical", {"task_id": task.id}, settings=app_settings)
    monkeypatch.setattr(supervisor, "get_price_series", lambda *a, **kw: pytest.fail("refetched"))
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"email": email, "password": password})
        done = wait_task(client, task.id)
        assert done["status"] == "completed", done
        saved = client.get(f"/api/reports/{done['report_id']}").json()
    with TestClient(app) as client:
        client.post("/api/auth/login", json={"email": email, "password": password})
        assert client.get(f"/api/reports/{done['report_id']}").json() == saved
    assert seeded.scalar(select(func.count()).select_from(ResearchReport)) == 1
    assert [agent["agent"] for agent in done["agents"]] == list(plan)
    assert all(a["attempts"] == 1 for a in done["agents"])


def test_scope_helpers_report_skipped_sections_and_note():
    full_plan = supervisor.plan_research(None)
    assert supervisor.skipped_sections_for_plan(full_plan) == []
    assert supervisor.scope_note_for_plan(full_plan, None) is None

    focused_plan = supervisor.plan_research("What is the maximum drawdown?")
    assert focused_plan == ("risk", "report")
    assert supervisor.skipped_sections_for_plan(focused_plan) == [
        "fundamental",
        "technical",
        "news",
    ]
    note = supervisor.scope_note_for_plan(focused_plan, "What is the maximum drawdown?")
    assert note is not None
    assert "risk" in note
    assert "fundamental, technical, news" in note


def test_saved_report_uses_deterministic_fallback_when_gemini_key_unset(
    auth_client, seeded, monkeypatch, app_settings
):
    monkeypatch.setattr(app_settings, "gemini_api_key", None)
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    task = run(auth_client, iid, question="What is the maximum drawdown?")
    assert task["status"] == "completed", task
    content = auth_client.get(f"/api/reports/{task['report_id']}").json()["content"]
    assert content["synthesis_mode"] == "deterministic"
    assert content["model"] == "deterministic-fallback"
    assert content["fallback_reason"]
    assert content["skipped_sections"] == ["fundamental", "technical", "news"]
    assert content["scope_note"]
    assert content["metrics"]["risk"]["maximum_drawdown"] < 0
    assert content["metrics"]["fundamentals"] is None
    for item in content["interpretations"]:
        assert reporting.QUANTITY.search(item["text"]) is None


def test_report_usage_counts_rejected_responses(auth_client, seeded, app_settings, monkeypatch):
    monkeypatch.setattr(app_settings, "gemini_api_key", SecretStr("test-key"))
    monkeypatch.setattr(app_settings, "report_input_usd_per_million", 1.0)
    monkeypatch.setattr(app_settings, "report_output_usd_per_million", 4.0)
    results = iter(["Unsupported 300%.", "The evidence suggests a mixed outlook."])

    def respond(*args, **kwargs):
        import json

        text = json.dumps({"interpretations": [{"text": next(results), "evidence_ids": [1]}]})
        return StringIO(json.dumps({
            "usageMetadata": {
                "promptTokenCount": 250, "candidatesTokenCount": 20, "thoughtsTokenCount": 5,
            },
            "candidates": [{"content": {"parts": [{"text": text}]}}],
        }))

    monkeypatch.setattr(reporting, "urlopen", respond)
    task = run(auth_client, instrument_id(seeded, "AAPL", "NASDAQ"))
    assert task["status"] == "completed"
    assert task["elapsed_ms"] > 0
    assert task["model_usage"] == {
        "input_tokens": 500, "output_tokens": 50, "estimated_cost_usd": pytest.approx(0.0007),
    }


def test_usage_without_prices_and_incomplete_attempts(app_settings):
    from app.services.usage import estimate, total_usage

    settings = app_settings.model_copy(update={"report_input_usd_per_million": None})
    usage = estimate(settings, {"promptTokenCount": 10, "candidatesTokenCount": 12})
    assert usage.estimated_cost_usd is None
    assert total_usage(1, [usage.model_dump()]) == usage
    assert total_usage(2, [usage.model_dump()]) is None
    assert estimate(settings, {}) is None
