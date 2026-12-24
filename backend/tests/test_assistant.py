from app.routes.assistant import _local_answer
from app.routes import assistant as assistant_routes
from types import SimpleNamespace
import requests


def test_assistant_explains_site_without_ai_provider():
    answer = _local_answer("How does this website work?", None, None)

    assert answer is not None
    assert "Generate report" in answer


def test_assistant_does_not_invent_missing_stock_reports():
    answer = _local_answer("What is the latest research status for TCS.NS?", "TCS.NS", None)

    assert "don’t see a saved research report" in answer
    assert "actual agent findings" in answer


def test_assistant_does_not_hide_provider_failure_with_generic_canned_reply():
    answer = _local_answer("I finally finished my first 10k run!", "AAPL", None)

    assert answer is None


def test_assistant_marks_provider_outage_retryable(monkeypatch):
    monkeypatch.setattr(assistant_routes, "_saved_context", lambda *_args: None)
    monkeypatch.setattr(assistant_routes, "AI_CHAT_API_KEY", "test-key")
    monkeypatch.setattr(
        assistant_routes.requests,
        "post",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            requests.HTTPError(response=SimpleNamespace(status_code=503))
        ),
    )

    result = assistant_routes.chat(
        assistant_routes.ChatRequest(message="Can you help me plan a study session?"),
        user=SimpleNamespace(id=1),
        db=None,
    )

    assert result["source"] == "ai_unavailable"
    assert result["retryable"] is True
    assert "temporarily unavailable" in result["answer"]


def test_assistant_greeting_is_conversational():
    assert "What’s on your mind?" in _local_answer("Hey!", "AAPL", None)


def test_assistant_explains_equisense_without_provider():
    answer = _local_answer("what is equisense ai", "AAPL", None)

    assert "EquiSense AI is this stock research dashboard" in answer
    assert "four analysis agents" in answer


def test_assistant_uses_latest_saved_report_context():
    saved = {
        "symbol": "TCS.NS",
        "created_at": "2026-12-21T10:00:00+00:00",
        "report": {
            "executive_summary": "Stored summary.",
            "executive_report": {"agent_summaries": {
                "technical": {"name": "Technical Agent", "execution_status": "completed", "summary": "MACD data available."},
            }},
        },
    }

    answer = _local_answer("What is the current research status?", "TCS.NS", saved)

    assert "Stored summary." in answer
    assert "MACD data available." in answer
    assert "may not reflect current market conditions" in answer
