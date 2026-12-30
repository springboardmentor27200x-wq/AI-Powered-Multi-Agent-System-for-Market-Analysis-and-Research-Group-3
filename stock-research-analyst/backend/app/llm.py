"""Optional LLM access. Everything works without it: the planner falls back to keyword rules and the
report summary to a template. The LLM only ever writes prose from facts it is given; it never
calculates anything, and its output is checked before use (see supervisor/guard.py)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResult:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, user: str, max_tokens: int = 800) -> LLMResult: ...


THINKING_HEADROOM = 4000


class AnthropicClient:
    """Claude via the official SDK (pip install anthropic). Not exercised in the offline test run."""

    def __init__(self, api_key: str, model: str, timeout: float = 30.0):
        self.api_key, self.model, self.timeout = api_key, model, timeout

    def complete(self, system: str, user: str, max_tokens: int = 800) -> LLMResult:
        try:
            import anthropic  # lazy: the rest of the app does not need the SDK
            client = anthropic.Anthropic(api_key=self.api_key, timeout=self.timeout)
            resp = client.messages.create(model=self.model, max_tokens=max_tokens + THINKING_HEADROOM,
                                          system=system, messages=[{"role": "user", "content": user}])
        except Exception as exc:  # noqa: BLE001 - network, auth, rate limit, missing SDK: all mean "no LLM this time"
            raise LLMError(f"{type(exc).__name__}: {exc}") from exc
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        if not text.strip() or getattr(resp, "stop_reason", None) == "max_tokens":
            raise LLMError("The model returned an empty or cut-off answer.")
        usage = getattr(resp, "usage", None)
        return LLMResult(text=text, model=self.model,
                         input_tokens=getattr(usage, "input_tokens", 0) or 0,
                         output_tokens=getattr(usage, "output_tokens", 0) or 0)
