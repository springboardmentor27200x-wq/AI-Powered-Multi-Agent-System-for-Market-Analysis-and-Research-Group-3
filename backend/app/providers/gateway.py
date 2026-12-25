"""Server-only HTTPS contract for a licensed market-data adapter."""

import json
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from zoneinfo import ZoneInfo

import pandas as pd
from pydantic import (
    AwareDatetime,
    Field,
    HttpUrl,
    StrictBool,
    StrictFloat,
    StrictInt,
    ValidationError,
    field_validator,
)

from app.config import Settings
from app.models import Period
from app.providers.base import (
    PRICE_COLUMNS,
    InstrumentRef,
    ProviderContractError,
    ProviderMeta,
    ProviderUnavailableError,
    UnknownSymbolError,
)
from app.providers.feed_contracts import FeedResponse
from app.providers.snapshot_cache import ProviderThrottled
from app.schemas.agents import Contract

MAX_RESPONSE_BYTES = 8_000_000


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None  # Never forward the Bearer header to a different endpoint.


def fetch(settings: Settings, path: str, **params) -> dict:
    if not settings.market_data_url or not settings.market_data_token:
        raise ProviderUnavailableError("Market data connection unavailable")
    token = settings.market_data_token.get_secret_value()
    url = f"{settings.market_data_url.rstrip('/')}/{path}?{urlencode(params)}"
    try:
        request = Request(url, headers={"Accept": "application/json"})
        request.add_unredirected_header("Authorization", f"Bearer {token}")
        with build_opener(NoRedirects).open(request, timeout=8) as response:
            if response.status != 200:
                raise ProviderUnavailableError("Invalid market data response")
            data = response.read(MAX_RESPONSE_BYTES + 1)
        if len(data) <= MAX_RESPONSE_BYTES:
            body = json.loads(data)
            # A misconfigured adapter could reflect the bearer credential into
            # headlines, links, company names or other user-visible data.
            if isinstance(body, dict) and token not in unquote(
                json.dumps(body, ensure_ascii=False)
            ):
                return body
    except HTTPError as exc:
        exc.close()
        if exc.code == 429:
            raise ProviderThrottled("Market data service throttled") from None
    except (OSError, HTTPException, ValueError, RecursionError):
        pass
    raise ProviderUnavailableError("Market data service unavailable")


class DailyBar(Contract):
    date: date
    open: StrictFloat
    high: StrictFloat
    low: StrictFloat
    close: StrictFloat
    adj_close: StrictFloat | None = Field(gt=0)
    volume: StrictInt = Field(ge=-(2**63), lt=2**63)
    is_adjusted: StrictBool

    @field_validator("date", mode="before")
    @classmethod
    def require_date(cls, value):
        if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
            raise ValueError("Expected a daily date")
        return value


class Prices(FeedResponse):
    currency: str
    timezone: str
    captured_at: AwareDatetime = Field(ge=datetime(1970, 1, 1, tzinfo=UTC))
    source_url: HttpUrl
    bars: list[DailyBar] = Field(max_length=2500)

    @field_validator("captured_at", mode="before")
    @classmethod
    def require_timestamp(cls, value):
        if not isinstance(value, str) or "T" not in value:
            raise ValueError("Expected an ISO timestamp")
        return value


class GatewayPrices:
    name = "gateway"

    def __init__(self, settings: Settings):
        self.settings = settings

    def fetch_daily(self, ref: InstrumentRef, period: Period) -> tuple[pd.DataFrame, ProviderMeta]:
        body = fetch(
            self.settings,
            "prices",
            symbol=ref.provider_symbol,
            exchange=ref.exchange,
            period=period.value,
        )
        try:
            data = Prices.model_validate(body)
        except ValidationError:
            raise ProviderUnavailableError("Invalid market data response") from None
        data.check_listing(ref)
        if data.currency != ref.currency or data.timezone != ref.timezone:
            raise ProviderContractError("Currency or timezone does not match the listing")
        url = data.source_url
        token = self.settings.market_data_token
        if (
            url.scheme != "https"
            or url.username
            or url.password
            or url.query
            or url.fragment
            or (token and token.get_secret_value() in unquote(str(url)))
        ):
            raise ProviderUnavailableError("Invalid public source link")
        if data.captured_at > datetime.now(UTC) + timedelta(minutes=5):
            raise ProviderUnavailableError("Invalid price capture timestamp")
        if not data.bars:
            raise UnknownSymbolError("No available prices")
        end = data.captured_at.astimezone(ZoneInfo(ref.timezone)).date()
        start = (pd.Timestamp(end) - pd.DateOffset(years=int(period.value[:-1]))).date()
        if any(bar.is_adjusted or not start <= bar.date <= end for bar in data.bars):
            raise ProviderUnavailableError("Expected raw prices for the requested period")
        frame = pd.DataFrame([b.model_dump() for b in data.bars], columns=PRICE_COLUMNS)
        return frame, ProviderMeta(
            currency=data.currency,
            exchange=data.exchange,
            timezone=data.timezone,
            source=self.name,
            captured_at=data.captured_at,
            as_of=max(frame.date),
            source_url=str(url),
        )
