"""News providers. The agent depends only on the `NewsProvider` protocol, so
NewsAPI can be swapped for Finnhub / an NSE-BSE announcements feed without touching it."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional, Protocol

from app.agents.schemas import NewsItem


class ProviderError(RuntimeError):
    pass


class NewsProvider(Protocol):
    def fetch(self, query: str, since: datetime, limit: int) -> list[NewsItem]: ...


class NewsAPIProvider:
    """https://newsapi.org/docs/endpoints/everything  (key from env NEWS_API_KEY).
    NOTE: not exercised in the sandbox (no network) - run an integration test with a real key."""
    URL = "https://newsapi.org/v2/everything"

    def __init__(self, api_key: Optional[str] = None, timeout: float = 10.0):
        self.api_key = api_key or os.environ.get("NEWS_API_KEY")
        self.timeout = timeout

    def fetch(self, query: str, since: datetime, limit: int) -> list[NewsItem]:
        import httpx  # lazy so the rest of the package imports without it
        if not self.api_key:
            raise ProviderError("NEWS_API_KEY is not configured.")
        try:
            resp = httpx.get(self.URL, timeout=self.timeout, headers={"X-Api-Key": self.api_key},
                             params={"q": query, "from": since.strftime("%Y-%m-%dT%H:%M:%S"),
                                     "sortBy": "publishedAt", "language": "en",
                                     "pageSize": min(limit, 100)})
        except httpx.HTTPError as exc:
            raise ProviderError(f"NewsAPI request failed: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderError(f"NewsAPI returned HTTP {resp.status_code}: {resp.text[:200]}")
        items = []
        for a in resp.json().get("articles", []):
            if not a.get("url") or not a.get("title") or not a.get("publishedAt"):
                continue
            items.append(NewsItem(
                title=a["title"], url=a["url"], description=a.get("description"),
                source_name=(a.get("source") or {}).get("name"),
                published_at=datetime.fromisoformat(a["publishedAt"].replace("Z", "+00:00")).astimezone(timezone.utc)))
        return items
