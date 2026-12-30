from app.llm import LLMResult
from app.services.assistant import answer
from tests.conftest import register
from tests.test_research_api import new_task, rclient  # noqa: F401  (fixture)

REPORT = {"sections": [{"id": "risk", "items": [{"text": "Maximum drawdown was 12.5%."}], "metrics": []}]}


class LLM:
    def __init__(self, text):
        self.text = text

    def complete(self, system, user, max_tokens=800):
        return LLMResult(self.text, "fake")


def test_grounding_rules():
    q = "What are the major risks?"
    assert answer(q, REPORT)["mode"] == "extract"
    assert answer("Should I buy it?", REPORT)["mode"] == "refused"
    assert answer("Who is the chief executive?", REPORT)["mode"] == "not_found"
    assert answer(q, REPORT, LLM("Drawdown reached 12.5% [E1]."))["mode"] == "llm"
    for bad in ("Drawdown reached 40.0% [E1].", "Drawdown reached 12.5%.", "Drawdown was 12.5% [E9]."):
        assert answer(q, REPORT, LLM(bad))["mode"] == "extract"


def test_api_ownership_and_history(rclient):
    owner = register(rclient)
    other = register(rclient, "b@example.com")
    tid = new_task(rclient, owner)
    rclient.post(f"/api/tasks/{tid}/research", json={}, headers=owner)
    body = {"task_id": tid, "question": "What are the major risks?"}
    assert rclient.post("/api/assistant/ask", json=body).status_code == 401
    assert rclient.post("/api/assistant/ask", json=body, headers=other).status_code == 404
    assert rclient.get(f"/api/assistant/history?task_id={tid}", headers=other).status_code == 404
    assert rclient.get("/api/assistant/reports", headers=other).json() == []
    assert rclient.post("/api/assistant/ask", json=body, headers=owner).status_code == 200
    rows = rclient.get(f"/api/assistant/history?task_id={tid}", headers=owner).json()
    assert len(rows) == 1 and rows[0]["stale"] is False
