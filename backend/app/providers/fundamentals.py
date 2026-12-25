"""Annual statement inputs in whole units of the issuer's reporting currency."""

import json
import math
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.request import Request, urlopen

import pandas as pd
import yfinance as yf

from app.providers.base import InstrumentRef, ProviderUnavailableError
from app.providers.feed_contracts import AnnualResponse
from app.providers.snapshot_cache import SnapshotCache
from app.schemas.agents import Source


class Index(dict[date, dict[str, float]]):
    """Annual data indexed by fiscal year end, plus an optional issuer sector."""

    sector: str | None = None


Snapshot = tuple[Index, float | None, list[Source]]
_STATEMENTS = SnapshotCache[Snapshot](ttl=1800, size=256, concurrency=3)
_ISSUERS = SnapshotCache[dict[str, int]](ttl=86400, size=1, concurrency=1)
SEC_TAGS = {
    "revenue": (
        "RevenueFromContractWithCustomerExcludingAssessedTax",
        "Revenues",
        "SalesRevenueNet",
    ),
    "income": ("NetIncomeLoss",),
    "equity": ("StockholdersEquity",),
    "current_debt": ("LongTermDebtCurrent",),
    "long_debt": ("LongTermDebtNoncurrent",),
}
YAHOO_ROWS = {
    "TotalRevenue": "revenue",
    "OperatingRevenue": "operating_revenue",
    "NetIncome": "income",
    "StockholdersEquity": "equity",
    "TotalDebt": "debt",
}


def sec_years(payload: dict, cutoff: date) -> Index:
    years = Index()
    facts = payload["facts"].get("us-gaap", {})
    for metric, tags in SEC_TAGS.items():
        for tag in tags:
            rows = facts.get(tag, {}).get("units", {}).get("USD", [])
            for row in sorted(rows, key=lambda item: item["filed"], reverse=True):
                end = date.fromisoformat(row["end"])
                if row["form"] not in {"10-K", "10-K/A"} or row["filed"] > cutoff.isoformat():
                    continue
                if metric in {"income", "revenue"}:
                    if not 330 <= (end - date.fromisoformat(row["start"])).days <= 400:
                        continue
                years.setdefault(end, {}).setdefault(metric, row["val"])
    for values in years.values():
        if {"current_debt", "long_debt"} <= values.keys():
            values["long_term_borrowings"] = values["current_debt"] + values["long_debt"]
    return years


def yahoo_years(income: pd.DataFrame, balance: pd.DataFrame) -> Index:
    years = Index()
    for frame in (income, balance):
        for label, metric in YAHOO_ROWS.items():
            if label in frame.index:
                for stamp, value in frame.loc[label].items():
                    if pd.notna(value) and math.isfinite(value):
                        years.setdefault(pd.Timestamp(stamp).date(), {})[metric] = float(value)
    return years


def sec_json(url: str, identity: str) -> dict:
    with urlopen(Request(url, headers={"User-Agent": identity}), timeout=15) as response:
        limit = 32 * 1024 * 1024
        payload = response.read(limit + 1)
        if len(payload) > limit:
            raise ProviderUnavailableError("SEC response exceeded the size limit.")
        return json.loads(payload)


def _issuer_ids(identity: str) -> dict[str, int]:
    companies = sec_json("https://www.sec.gov/files/company_tickers.json", identity)
    return {row["ticker"]: int(row["cik_str"]) for row in companies.values()}


def load_statements(ref: InstrumentRef, cutoff: date, settings) -> Snapshot:
    if settings.provider_mode == "recorded":
        if settings.environment != "test":
            raise ProviderUnavailableError("Recorded statements are restricted to tests.")
        path = Path(settings.fixtures_dir) / "fundamentals.json"
        entry = json.loads(path.read_text()).get(ref.provider_symbol)
        if not entry or cutoff < date.fromisoformat(entry["available"]):
            raise ProviderUnavailableError(
                "No fundamentals fixture available by the requested date"
            )
        source = Source(
            title=f"Synthetic annual statements and valuation for {ref.provider_symbol}",
            currency=ref.currency,
            url=f"https://example.org/synthetic-fundamentals/{ref.provider_symbol}",
            retrieved_at=entry["available"] + "T00:00:00Z",
        )
        return (
            Index({date.fromisoformat(k): v for k, v in entry["years"].items()}),
            entry["market_cap"],
            [source],
        )
    gateway = getattr(settings, "market_data_url", None)
    if gateway:
        return _STATEMENTS.get(
            (str(gateway), ref, cutoff),
            lambda: _licensed_statements(ref, cutoff, settings),
        )
    identity = settings.sec_user_agent if ref.market == "US" else ""
    # Never reuse today's market cap for a historical SEC request after midnight.
    today = datetime.now(UTC).date()
    key = (ref, cutoff, today, identity)
    return _STATEMENTS.get(key, lambda: _live_statements(ref, cutoff, identity))


def _licensed_statements(ref: InstrumentRef, cutoff: date, settings) -> Snapshot:
    from app.providers.gateway import fetch

    raw = fetch(
        settings,
        "fundamentals",
        symbol=ref.provider_symbol,
        exchange=ref.exchange,
        as_of=cutoff.isoformat(),
    )
    data = AnnualResponse.model_validate(raw)
    data.check_listing(ref)
    years = Index()
    years.sector = data.sector
    for row in data.statements:
        if row.fiscal_year_end > cutoff:
            raise ProviderUnavailableError("Statement outside the requested date range.")
        values = row.model_dump(exclude={"fiscal_year_end"}, exclude_none=True)
        if values:
            years[row.fiscal_year_end] = values
    cap = None
    sources = [data.source]
    if data.market_cap_source and (
        ref.currency == data.source.currency == data.market_cap_source.currency
    ):
        cap = data.market_cap
        # The report builder uses this title to attach the second citation to P/E and P/B.
        sources.append(
            data.market_cap_source.model_copy(update={"title": "Current market capitalization"})
        )
    for source in sources:
        stamp = source.updated_at or source.published_at
        if stamp and stamp.astimezone(UTC).date() > cutoff:
            raise ProviderUnavailableError("Source published after the requested cutoff.")
    return years, cap, sources


def _live_statements(ref: InstrumentRef, cutoff: date, identity: str) -> Snapshot:
    now = datetime.now(UTC)
    ticker = yf.Ticker(ref.provider_symbol)
    info = None
    statement_currency = "USD"
    if identity:
        cik = _ISSUERS.get(identity, lambda: _issuer_ids(identity)).get(ref.symbol)
        if cik is None:
            raise ProviderUnavailableError("No SEC issuer mapping")
        url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010}.json"
        years = sec_years(sec_json(url, identity), cutoff)
        sources = [
            Source(
                title="SEC annual filing facts",
                url=url,
                retrieved_at=now,
                currency=statement_currency,
            )
        ]
    else:
        if cutoff != now.date():
            message = (
                "Historical US statements require a configured SEC data source"
                if ref.market == "US"
                else "Yahoo Finance statements support current snapshots only"
            )
            raise ProviderUnavailableError(message)
        info = ticker.get_info()
        statement_currency = info.get("financialCurrency")
        if not (
            isinstance(statement_currency, str)
            and len(statement_currency) == 3
            and statement_currency.isalpha()
            and statement_currency.isupper()
        ):
            raise ProviderUnavailableError("Statement currency is missing or invalid")
        years = yahoo_years(
            ticker.get_income_stmt(pretty=False), ticker.get_balance_sheet(pretty=False)
        )
        if isinstance(sector := info.get("sector"), str) and 0 < len(sector) <= 64:
            years.sector = {
                "Technology": "Information Technology",
                "Financial Services": "Financials",
                "Healthcare": "Health Care",
                "Consumer Defensive": "Consumer Staples",
                "Consumer Cyclical": "Consumer Discretionary",
                "Basic Materials": "Materials",
            }.get(sector, sector)
        if not years:
            raise ProviderUnavailableError("Yahoo Finance returned no usable annual statements")
        sources = [
            Source(
                title="Yahoo Finance annual statements",
                currency=statement_currency,
                retrieved_at=now,
                url=f"https://finance.yahoo.com/quote/{ref.provider_symbol}/financials/",
            )
        ]
    cap = None
    if cutoff == now.date():
        try:
            quote = ticker.get_info() if info is None else info
            if quote.get("currency") == ref.currency == statement_currency:
                cap = quote.get("marketCap")
        except Exception:
            cap = None
        if isinstance(cap, (int, float)) and cap > 0 and math.isfinite(cap):
            sources.append(
                Source(
                    title="Current market capitalization",
                    currency=ref.currency,
                    retrieved_at=now,
                    url=f"https://finance.yahoo.com/quote/{ref.provider_symbol}/",
                )
            )
        else:
            cap = None
    return years, cap, sources
