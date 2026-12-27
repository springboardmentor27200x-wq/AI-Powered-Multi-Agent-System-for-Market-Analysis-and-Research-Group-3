
from typing import Optional

from pydantic import BaseModel, ConfigDict


class NewsAnalysisInput(BaseModel):
    ticker: str
    company_name: Optional[str] = None


class NewsArticle(BaseModel):
    headline: str
    summary: Optional[str] = None
    source: Optional[str] = None
    url: Optional[str] = None
    published_at: Optional[str] = None
    sentiment: str
    positive_score: int
    negative_score: int


class NewsAnalysisOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    agent_name: str
    ticker: str
    company_news_count: int
    market_news_count: int
    company_news: list[NewsArticle]
    market_news: list[NewsArticle]
    sentiment_method: str
    status: str
