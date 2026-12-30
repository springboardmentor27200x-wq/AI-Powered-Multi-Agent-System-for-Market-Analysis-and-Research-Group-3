"""Sentiment + event tagging.

Default classifier is a small transparent lexicon (fast, free, reproducible) with
simple negation handling. It is deliberately crude: swap in an LLM or FinBERT by
implementing `classify(text) -> (label, score)`; the agent only needs that method."""
from __future__ import annotations

import re
from typing import Protocol

POSITIVE = {"beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "rally", "gain", "gains",
            "growth", "record", "profit", "upgrade", "upgrades", "outperform", "strong", "boost", "wins",
            "approval", "approved", "expands", "raises", "raised", "dividend", "buyback", "exceeds", "optimistic"}
NEGATIVE = {"miss", "misses", "plunge", "plunges", "fall", "falls", "drop", "drops", "slump", "loss", "losses",
            "downgrade", "downgrades", "underperform", "weak", "decline", "declines", "probe", "lawsuit",
            "fraud", "fine", "fined", "penalty", "recall", "layoffs", "cuts", "default", "warning", "investigation",
            "bankruptcy", "ban", "halts", "halted", "concern", "concerns"}
NEGATORS = {"not", "no", "never", "without", "fails", "failed"}

# Whole-word patterns: plain substring matching tagged "Bank" as a ban, "steps" as EPS, and any mention of Q2 as earnings.
EVENT_PATTERNS = {
    "earnings": [r"earnings", r"quarterly results", r"q[1-4] (?:results|earnings|profit|net profit|revenue)",
                 r"(?:net )?profit", r"revenue", r"eps", r"guidance"],
    "acquisition": [r"acquire[sd]?", r"acquisitions?", r"mergers?", r"takeovers?", r"buyouts?", r"stakes?", r"deals?"],
    "regulatory": [r"sebi", r"regulators?", r"regulatory(?: approval)?", r"antitrust", r"fines?", r"fined", r"penalt(?:y|ies)",
                   r"probes?", r"investigations?", r"lawsuits?", r"compliance", r"bans?", r"banned"],
}
_EVENT_RES = {ev: re.compile(r"\b(?:" + "|".join(pats) + r")\b", re.IGNORECASE) for ev, pats in EVENT_PATTERNS.items()}


class SentimentClassifier(Protocol):
    def classify(self, text: str) -> tuple[str, float]: ...


class LexiconSentimentClassifier:
    def __init__(self, threshold: float = 0.15):
        self.threshold = threshold

    def classify(self, text: str) -> tuple[str, float]:
        tokens = re.findall(r"[a-z']+", text.lower())
        pos = neg = 0
        for i, t in enumerate(tokens):
            negated = i > 0 and tokens[i - 1] in NEGATORS
            if t in POSITIVE:
                neg, pos = (neg + 1, pos) if negated else (neg, pos + 1)
            elif t in NEGATIVE:
                pos, neg = (pos + 1, neg) if negated else (pos, neg + 1)
        total = pos + neg
        if total == 0:
            return "neutral", 0.0
        score = (pos - neg) / total
        label = "positive" if score > self.threshold else "negative" if score < -self.threshold else "neutral"
        return label, score


def tag_events(text: str) -> list[str]:
    return [ev for ev, rx in _EVENT_RES.items() if rx.search(text)]
