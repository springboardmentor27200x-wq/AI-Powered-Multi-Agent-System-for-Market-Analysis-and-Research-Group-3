"""Checks on LLM-written text before it goes into a report: no number that was not in the facts the
model was given, and no investment advice. If a check fails the report uses its template text."""
from __future__ import annotations

import re

_NUMBER = re.compile(r"-?\d[\d,]*\.?\d*")
_ADVICE = re.compile(r"\b(buy|sell|you should|we recommend|i recommend|recommend(?:s|ed)? (?:to|that)|price target)\b", re.IGNORECASE)


def _numbers(text: str) -> list[float]:
    out = []
    for raw in _NUMBER.findall(text):
        try:
            out.append(float(raw.replace(",", "").rstrip(".")))
        except ValueError:
            continue
    return out


def unsupported_numbers(text: str, facts: str) -> list[float]:
    """Numbers in `text` that cannot be matched to a number in `facts` (to within rounding)."""
    allowed = _numbers(facts)
    bad = []
    for n in _numbers(text):
        if float(n).is_integer() and (abs(n) <= 10 or 1900 <= abs(n) <= 2100):
            continue  # counts like "four agents", and years
        if not any(abs(n - a) <= max(0.051, 0.005 * abs(a)) for a in allowed):
            bad.append(n)
    return bad


def check_llm_text(text: str, facts: str) -> tuple[bool, str]:
    """(ok, reason). `reason` explains a rejection."""
    if not text.strip():
        return False, "the model returned no text"
    if _ADVICE.search(text):
        return False, "the text contained investment-advice wording"
    bad = unsupported_numbers(text, facts)
    if bad:
        return False, "the text used numbers that are not in the facts: " + ", ".join(f"{b:g}" for b in bad[:4])
    return True, ""
