"""News & Sentiment Agent. Never fabricates news: if retrieval fails after bounded
retries the output is UNAVAILABLE with no items; every item carries a URL + date."""
from __future__ import annotations

import re
import time
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from app.agents.common import guarded
from app.agents.schemas import AgentOutput, AgentStatus, Finding, Metric, NewsItem, SourceRef, utcnow
from app.services.news_provider import NewsProvider, ProviderError
from app.services.sentiment import LexiconSentimentClassifier, SentimentClassifier, tag_events

CONFLICT_SHARE = 0.25   # both positive and negative share >= 25% => conflicting coverage


def _norm(title: str) -> str:
    return re.sub(r"\W+", " ", title.lower()).strip()


_LEGAL_SUFFIX = re.compile(r"[,\s]+(limited|ltd\.?|inc\.?|incorporated|corporation|corp\.?|co\.?|plc|llc|n\.v\.|s\.a\.)$",
                           re.IGNORECASE)


def short_company_name(name: Optional[str]) -> Optional[str]:
    """'Reliance Industries Limited' -> 'Reliance Industries' (how headlines usually name it)."""
    if not name:
        return None
    prev = None
    while prev != name:
        prev, name = name, _LEGAL_SUFFIX.sub("", name.strip())
    return name.strip() or None


def _patterns(ticker: str, company_name: Optional[str]) -> list[re.Pattern]:
    """Word-boundary patterns, so ticker 'ITC' does not match 'switch'."""
    terms = {t for t in (company_name, short_company_name(company_name)) if t}
    base = ticker.split(".")[0]
    if len(base) >= 3:                      # 1-2 letter tickers are too ambiguous on their own
        terms.add(base)
    return [re.compile(rf"(?<!\w){re.escape(t)}(?!\w)", re.IGNORECASE) for t in terms]


class NewsSentimentAgent:
    name = "news"

    def __init__(self, provider: NewsProvider, classifier: Optional[SentimentClassifier] = None,
                 max_retries: int = 2, backoff_seconds: float = 1.0,
                 sleep: Callable[[float], None] = time.sleep,
                 summarizer: Optional[Callable[[list[dict]], str]] = None):
        """`summarizer` (optional LLM hook) receives ONLY the retrieved items as dicts and
        returns a short 'why it matters' paragraph; it is labelled as AI interpretation."""
        self.provider = provider
        self.classifier = classifier or LexiconSentimentClassifier()
        self.max_retries, self.backoff, self.sleep = max_retries, backoff_seconds, sleep
        self.summarizer = summarizer

    def run(self, ticker: str, company_name: Optional[str] = None, days: int = 14,
            max_items: int = 20, now: Optional[datetime] = None) -> AgentOutput:
        return guarded(self.name, ticker, lambda: self._analyze(ticker, company_name, days, max_items, now or utcnow()))

    def _fetch_with_retries(self, query: str, since: datetime, limit: int):
        last_err: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                return self.provider.fetch(query, since, limit), attempt
            except ProviderError as exc:
                last_err = exc
                if attempt < self.max_retries:
                    self.sleep(self.backoff * (2 ** attempt))
        raise last_err  # type: ignore[misc]

    def _analyze(self, ticker, company_name, days, max_items, now) -> AgentOutput:
        since = now - timedelta(days=days)
        short = short_company_name(company_name)
        query = f'"{short}"' if short else ticker.split(".")[0]
        try:
            raw, attempt = self._fetch_with_retries(query, since, max_items * 3)
        except ProviderError as exc:
            return AgentOutput(agent_name=self.name, ticker=ticker, status=AgentStatus.UNAVAILABLE,
                               error=str(exc), retryable=True,
                               limitations=[f"News retrieval failed after {self.max_retries + 1} attempts; "
                                            "news analysis is unavailable and no news was inferred."])
        items, dropped = self._clean(raw, ticker, company_name, since, now)
        limitations = ["Sentiment is lexicon-based and approximate; headline/description text only, not full articles."]
        if dropped:
            limitations.append(f"{dropped} retrieved article(s) were dropped (duplicates, off-topic, missing date/URL, or outside the {days}-day window).")
        if attempt:
            limitations.append(f"Retrieval succeeded after {attempt} retr{'y' if attempt == 1 else 'ies'}.")
        if not items:
            return AgentOutput(agent_name=self.name, ticker=ticker, status=AgentStatus.PARTIAL,
                               metrics={"article_count": Metric(name="article_count", value=0, unit="count")},
                               findings=[Finding(statement=f"No relevant articles found in the last {days} days.", kind="fact")],
                               limitations=limitations + ["Absence of articles is not evidence of absence of events."])

        rows, sources = [], []
        for it in sorted(items, key=lambda i: i.published_at, reverse=True)[:max_items]:
            text = f"{it.title}. {it.description or ''}"
            label, score = self.classifier.classify(text)
            rows.append({"title": it.title, "url": it.url, "source": it.source_name,
                         "published_at": it.published_at.isoformat(), "sentiment": label,
                         "score": round(score, 3), "events": tag_events(text)})
            sources.append(SourceRef(title=it.title, url=it.url, source_type="news",
                                     published_at=it.published_at, retrieved_at=now))
        n = len(rows)
        counts = {k: sum(r["sentiment"] == k for r in rows) for k in ("positive", "negative", "neutral")}
        net = (counts["positive"] - counts["negative"]) / n
        metrics = {
            "article_count": Metric(name="article_count", value=n, unit="count"),
            "positive_share": Metric(name="positive_share", value=counts["positive"] / n, unit="ratio"),
            "negative_share": Metric(name="negative_share", value=counts["negative"] / n, unit="ratio"),
            "neutral_share": Metric(name="neutral_share", value=counts["neutral"] / n, unit="ratio"),
            "net_sentiment": Metric(name="net_sentiment", value=net, unit="ratio",
                                    note="(positive - negative) / total, range -1..1"),
        }
        findings = [Finding(
            statement=f"{n} articles: {counts['positive']} positive, {counts['negative']} negative, {counts['neutral']} neutral.",
            kind="calculated", evidence=["article_count", "net_sentiment"])]
        for ev in ("earnings", "acquisition", "regulatory"):
            hits = [r for r in rows if ev in r["events"]]
            if hits:
                findings.append(Finding(statement=f"{len(hits)} article(s) relate to {ev} events (keyword-tagged).",
                                        kind="calculated", severity="info"))
                labels = {h["sentiment"] for h in hits}
                if {"positive", "negative"} <= labels:
                    findings.append(Finding(statement=f"Coverage of {ev} events is mixed (both positive and negative articles).",
                                            kind="interpretation", severity="medium"))
        if counts["positive"] / n >= CONFLICT_SHARE and counts["negative"] / n >= CONFLICT_SHARE:
            findings.append(Finding(statement="Overall news coverage is conflicting: substantial positive and negative shares.",
                                    kind="interpretation", severity="medium",
                                    evidence=["positive_share", "negative_share"]))
        if self.summarizer:
            try:
                findings.append(Finding(statement="AI summary: " + self.summarizer(rows).strip(),
                                        kind="interpretation", severity="info"))
            except Exception as exc:  # noqa: BLE001
                limitations.append(f"AI summary unavailable ({type(exc).__name__}).")
        return AgentOutput(agent_name=self.name, ticker=ticker, status=AgentStatus.SUCCESS, metrics=metrics,
                           findings=findings, sources=sources, limitations=limitations,
                           artifacts={"items": rows, "window_days": days,
                                      "newest_article": rows[0]["published_at"]})

    @staticmethod
    def _clean(raw: list[NewsItem], ticker, company_name, since, now):
        seen_urls, seen_titles, kept, dropped = set(), set(), [], 0
        patterns = _patterns(ticker, company_name)
        for it in raw:
            pub = it.published_at if it.published_at.tzinfo else it.published_at.replace(tzinfo=timezone.utc)
            it = it.model_copy(update={"published_at": pub})
            hay = f"{it.title} {it.description or ''}"
            if (not it.url or it.url in seen_urls or _norm(it.title) in seen_titles
                    or pub < since or pub > now + timedelta(hours=1)
                    or not any(pt.search(hay) for pt in patterns)):
                dropped += 1
                continue
            seen_urls.add(it.url); seen_titles.add(_norm(it.title)); kept.append(it)
        return kept, dropped
