import logging
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlparse

import requests
from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.config import NEWSDATA_API_KEY
from app.db.models import User
from app.dependencies import get_current_user
from app.services.provider_cache import load_snapshot, save_snapshot

router = APIRouter()
CACHE_TTL_SECONDS = 15 * 60
ARTICLES_PER_PAGE = 10
MAX_NEWS_PAGES = 20
_news_cache = {}
_news_lock = Lock()
logger = logging.getLogger(__name__)


def _sentiment_score(item: dict):
    stats = item.get("sentiment_stats") or {}
    try:
        positive = float(stats.get("positive", 0))
        negative = float(stats.get("negative", 0))
        if positive or negative:
            return round((positive - negative) / 100, 4)
    except (TypeError, ValueError):
        pass
    label = str(item.get("sentiment") or "").lower()
    return {"positive": 0.5, "neutral": 0.0, "negative": -0.5}.get(label)


def _provider_query(symbol: str) -> str:
    # NewsData.io's current market endpoint rejects its documented `symbol`
    # filter for some keys, so search the ticker text instead.
    return re.sub(r"\.(NS|BO)$", "", symbol, flags=re.IGNORECASE)


def _is_paid_plan_placeholder(value: str) -> bool:
    return bool(re.fullmatch(r"only available in paid plans[.!]?", value.strip(), flags=re.IGNORECASE))


def _clean_cached_articles(articles):
    cleaned = []
    for article in articles:
        if isinstance(article, dict) and _is_paid_plan_placeholder(str(article.get("snippet") or "")):
            cleaned.append({**article, "snippet": ""})
        else:
            cleaned.append(article)
    return cleaned


def _normalize_articles(results):
    articles = []
    for item in results:
        if not isinstance(item, dict) or not item.get("title"):
            continue
        url = item.get("link") or ""
        parsed_url = urlparse(url)
        if parsed_url.scheme not in ("http", "https") or not parsed_url.netloc:
            continue
        summary = str(item.get("ai_summary") or "").strip()
        description = str(item.get("description") or "").strip()
        snippet = description if _is_paid_plan_placeholder(summary) else summary or description
        if _is_paid_plan_placeholder(snippet):
            snippet = ""
        articles.append(
            {
                "id": str(item.get("article_id") or url),
                "title": str(item["title"])[:500],
                "snippet": snippet[:400],
                "source": str(item.get("source_name") or parsed_url.netloc)[:200],
                "url": url,
                "published_at": item.get("pubDate"),
                "sentiment": _sentiment_score(item),
            }
        )
    return articles


def _fetch_company_news_live(symbol: str, page: int = 1):
    if not NEWSDATA_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="Company news is not configured. Add NEWSDATA_API_KEY to backend/.env and restart the API.",
        )

    with _news_lock:
        cached_at, pages = _news_cache.get(symbol, (0, {}))
        if monotonic() - cached_at >= CACHE_TTL_SECONDS:
            pages = {}

        for page_number in range(1, page + 1):
            if page_number in pages:
                continue
            if page_number > 1:
                previous = pages.get(page_number - 1)
                next_page = previous.get("nextPage") if previous else None
                if not next_page:
                    pages[page_number] = {"articles": [], "nextPage": None}
                    continue
            else:
                next_page = None

            params = {
                "q": _provider_query(symbol),
                "language": "en",
                "size": ARTICLES_PER_PAGE,
            }
            if next_page:
                params["page"] = next_page
            try:
                response = requests.get(
                    "https://newsdata.io/api/1/market",
                    params=params,
                    headers={"X-ACCESS-KEY": NEWSDATA_API_KEY},
                    timeout=20,
                )
                response.raise_for_status()
                payload = response.json()
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else 502
                logger.warning("NewsData.io returned HTTP %s for %s", status_code, symbol)
                if status_code in (401, 403):
                    raise HTTPException(status_code=503, detail="NewsData.io rejected the news API key or plan.") from exc
                if status_code == 429:
                    raise HTTPException(status_code=429, detail="The NewsData.io API quota or rate limit was reached.") from exc
                raise HTTPException(status_code=502, detail="The news provider is temporarily unavailable.") from exc
            except requests.RequestException as exc:
                logger.warning("NewsData.io request failed for %s (%s)", symbol, type(exc).__name__)
                raise HTTPException(status_code=502, detail="The news provider is temporarily unavailable.") from exc
            except ValueError as exc:
                raise HTTPException(status_code=502, detail="The news provider returned an invalid response.") from exc

            if not isinstance(payload, dict):
                raise HTTPException(status_code=502, detail="The news provider returned an unexpected response.")
            if payload.get("status") == "error":
                code = str(payload.get("code", "")).lower()
                message = str(payload.get("message") or "")
                logger.warning("NewsData.io error for %s (code=%s)", symbol, code[:80])
                if "limit" in code or "quota" in code:
                    raise HTTPException(status_code=429, detail="The NewsData.io API quota or rate limit was reached.")
                if "auth" in code or "key" in code:
                    raise HTTPException(status_code=503, detail="NewsData.io rejected the news API key or plan.")
                raise HTTPException(status_code=502, detail=message[:200] or "NewsData.io could not complete this request.")

            pages[page_number] = {
                "articles": _normalize_articles(payload.get("results") or []),
                "nextPage": payload.get("nextPage"),
            }

        _news_cache[symbol] = (monotonic(), pages)
        page_data = pages.get(page, {"articles": [], "nextPage": None})
        result = {
            "symbol": symbol,
            "articles": page_data["articles"],
            "window_days": 2,
            "page": page,
            "has_more": bool(page_data.get("nextPage")),
        }
        save_snapshot("company_news", f"{symbol}:{page}", result)
        return result


def fetch_company_news(symbol: str, page: int = 1):
    try:
        return _fetch_company_news_live(symbol, page)
    except HTTPException as exc:
        snapshot = load_snapshot("company_news", f"{symbol}:{page}")
        if not snapshot:
            raise
        result, fetched_at = snapshot
        result = {**result, "articles": _clean_cached_articles(result.get("articles") or [])}
        logger.info("Serving stored news snapshot for %s after provider failure (%s)", symbol, exc.status_code)
        return {**result, "stale": True, "retrieved_at": fetched_at.isoformat(),
                "stale_reason": "Live company news was unavailable; showing the last successful snapshot."}


@router.get("")
def get_company_news(
    symbol: str = Query(..., min_length=1),
    page: int = Query(1, ge=1, le=MAX_NEWS_PAGES),
    current_user: User = Depends(get_current_user),
):
    normalized_symbol = symbol.strip().upper()
    if not re.fullmatch(r"[A-Z0-9.^_&-]{1,15}", normalized_symbol):
        raise HTTPException(status_code=422, detail="Enter a valid stock ticker symbol")
    return fetch_company_news(normalized_symbol, page)
