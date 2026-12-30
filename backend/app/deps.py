from functools import lru_cache

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pymongo.database import Database

from app.config import get_settings
from app.database import get_db
from app.llm import AnthropicClient, LLMClient
from app.models import USERS
from app.security import decode_token
from app.services.analysis import AnalysisService
from app.services.market_data import MarketDataService, YFinanceProvider
from app.services.news_provider import NewsAPIProvider, NewsProvider

_bearer = HTTPBearer(auto_error=False)


@lru_cache
def get_market_service() -> MarketDataService:
    return MarketDataService(YFinanceProvider(), cache_ttl=get_settings().cache_ttl_seconds)


@lru_cache
def get_news_provider() -> NewsProvider | None:
    """None when no NEWS_API_KEY is configured; the news agent then reports 'unavailable'."""
    key = get_settings().news_api_key
    return NewsAPIProvider(api_key=key) if key else None


def get_analysis_service(
    db: Database = Depends(get_db),
    market: MarketDataService = Depends(get_market_service),
    news: NewsProvider | None = Depends(get_news_provider),
) -> AnalysisService:
    s = get_settings()
    return AnalysisService(db, market, news, news_days=s.news_lookback_days,
                           news_max_items=s.news_max_items, max_retries=s.agent_max_retries)


@lru_cache
def get_llm() -> LLMClient | None:
    """None without an API key: planning falls back to keyword rules and the summary to a template."""
    s = get_settings()
    return AnthropicClient(api_key=s.anthropic_api_key, model=s.llm_model) if s.anthropic_api_key else None


def get_workflow_service(
    db: Database = Depends(get_db),
    market: MarketDataService = Depends(get_market_service),
    news: NewsProvider | None = Depends(get_news_provider),
) -> AnalysisService:
    """Like get_analysis_service, but the agents do not retry on their own: the supervisor owns retries."""
    s = get_settings()
    return AnalysisService(db, market, news, news_days=s.news_lookback_days, news_max_items=s.news_max_items, max_retries=0)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(401, detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Database = Depends(get_db),
) -> dict:
    if creds is None:
        raise _unauthorized("Not authenticated.")
    try:
        payload = decode_token(creds.credentials)
        user = db[USERS].find_one({"_id": ObjectId(payload["sub"])})
    except (jwt.PyJWTError, InvalidId, TypeError, KeyError):
        raise _unauthorized("Invalid or expired token.")
    if user is None:
        raise _unauthorized("Account no longer exists.")
    return user
