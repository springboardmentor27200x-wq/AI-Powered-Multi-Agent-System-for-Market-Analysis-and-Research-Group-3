"""Validated, public inputs for the licensed market data adapter."""

from datetime import UTC, date, datetime, timedelta

from pydantic import Field, StrictBool, StrictFloat, model_validator

from app.providers.base import InstrumentRef, ProviderUnavailableError
from app.schemas.agents import Contract, Source


class FeedSource(Source):
    title: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def check_source(self):
        if self.url.username or self.url.password or not self.title.strip():
            raise ValueError("Expected a public source URL and title")
        if self.retrieved_at > datetime.now(UTC) + timedelta(minutes=5):
            raise ValueError("Future retrieval timestamp")
        if self.published_at and self.published_at > (self.updated_at or self.retrieved_at):
            raise ValueError("Publication after update or retrieval")
        if self.updated_at and self.updated_at > self.retrieved_at:
            raise ValueError("Update after retrieval")
        return self


class FeedResponse(Contract):
    symbol: str
    exchange: str

    def check_listing(self, ref: InstrumentRef) -> None:
        if self.symbol != ref.provider_symbol or self.exchange != ref.exchange:
            raise ProviderUnavailableError("Unexpected listing in market data response.")


class AnnualPeriod(Contract):
    fiscal_year_end: date
    revenue: StrictFloat | None = None
    operating_revenue: StrictFloat | None = None
    income: StrictFloat | None = None
    debt: StrictFloat | None = None
    equity: StrictFloat | None = None


class FinancialSource(FeedSource):
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class AnnualResponse(FeedResponse):
    sector: str | None = Field(default=None, min_length=1, max_length=64)
    statements: list[AnnualPeriod] = Field(min_length=1, max_length=50)
    source: FinancialSource
    market_cap: StrictFloat | None = Field(default=None, gt=0)
    market_cap_source: FinancialSource | None = None

    @model_validator(mode="after")
    def check_statements(self):
        if (self.market_cap is None) != (self.market_cap_source is None):
            raise ValueError("Market cap and source must be supplied together")
        if len({row.fiscal_year_end for row in self.statements}) != len(self.statements):
            raise ValueError("Duplicate fiscal year")
        return self


class NewsSource(FeedSource):
    publisher: str = Field(min_length=1, max_length=200)


class Article(Contract):
    source: NewsSource
    excerpt: str = Field(default="", max_length=2000)
    official: StrictBool = False


class NewsResponse(FeedResponse):
    items: list[Article] = Field(max_length=100)
