"""Tests for Phase 7E backend-enforced restricted academic Gemini authorization & cache upgrade."""

import types

from backend.app.core.config import settings
from backend.app.services.gemini_service import gemini_service
from backend.app.services.provider_governance import (
    gemini_user_scope,
    is_caller_authorized_for_gemini,
    is_user_authorized_for_gemini,
)


def test_restricted_mode_blocks_unlisted_user_and_missing_scope(monkeypatch):
    monkeypatch.setattr(settings, "ACADEMIC_DEMO_MODE", True)
    monkeypatch.setattr(settings, "GEMINI_RESTRICTED_ACCESS", True)
    monkeypatch.setattr(settings, "GEMINI_AUTHORIZED_USER_EMAILS", "mentor@example.in,student@college.ac.in")
    monkeypatch.setattr(settings, "GEMINI_ENABLED", True)
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "AIzaFakeKeyForUnitTestOnly1234567890")

    unlisted_user = types.SimpleNamespace(id=50, email="stranger@example.com", role="USER", is_active=True)
    ok_u, reason_u = is_user_authorized_for_gemini(unlisted_user)
    assert ok_u is False
    assert "ACADEMIC_DEMO_AI_RESTRICTED" in (reason_u or "")

    # Missing caller context fails closed inside restricted mode
    ok_missing, _ = is_caller_authorized_for_gemini()
    assert ok_missing is False

    # Authorized academic evaluator is allowed
    allowed_user = types.SimpleNamespace(id=51, email="Mentor@Example.IN", role="USER", is_active=True)
    ok_a, reason_a = is_user_authorized_for_gemini(allowed_user)
    assert ok_a is True and reason_a is None

    # Inactive allowed user is rejected
    inactive_user = types.SimpleNamespace(id=52, email="mentor@example.in", role="USER", is_active=False)
    ok_i, _ = is_user_authorized_for_gemini(inactive_user)
    assert ok_i is False

    # GeminiService never invokes SDK for unlisted user even when GEMINI_ENABLED=True
    called = []
    monkeypatch.setattr(gemini_service, "_client", types.SimpleNamespace(models=types.SimpleNamespace(generate_content=lambda **kw: called.append(kw))))
    with gemini_user_scope(unlisted_user):
        res = gemini_service.generate_json_interpretation(
            prompt="Analyze INFY",
            system_instruction="JSON",
            fallback_data={"summary": "fallback", "ai_available": False, "model_name": "None"},
        )
    assert called == []
    assert res["ai_available"] is False
    assert res["model_name"] == "None"
    assert "ACADEMIC_DEMO_AI_RESTRICTED" in (res.get("fallback_reason") or "")
