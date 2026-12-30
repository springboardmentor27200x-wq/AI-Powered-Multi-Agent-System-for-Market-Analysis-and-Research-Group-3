import sys
from types import SimpleNamespace as NS

import pytest

from app.llm import AnthropicClient, LLMError


def _fake_sdk(monkeypatch, text, seen):
    def create(**kw):
        seen.update(kw)
        return NS(content=[NS(type="thinking"), NS(type="text", text=text)], usage=None, stop_reason="end_turn")
    monkeypatch.setitem(sys.modules, "anthropic", NS(Anthropic=lambda **kw: NS(messages=NS(create=create))))


def test_no_sampling_parameters_and_room_for_thinking(monkeypatch):
    seen = {}
    _fake_sdk(monkeypatch, "ok", seen)
    assert AnthropicClient("k", "claude-sonnet-5-5").complete("s", "u", max_tokens=200).text == "ok"
    assert not {"temperature", "top_p", "top_k"} & set(seen) and seen["max_tokens"] > 200


def test_empty_answer_is_an_error(monkeypatch):
    _fake_sdk(monkeypatch, "", {})
    with pytest.raises(LLMError):
        AnthropicClient("k", "m").complete("s", "u")
