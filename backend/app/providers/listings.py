"""Live security directories, with separate adapters for a licensed feed and local use."""

import csv
import gzip
import io
import json
import re
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen

from app.config import Settings
from app.models import Exchange, Market
from app.providers import gateway
from app.providers.base import EXPECTED_CURRENCY, EXPECTED_TIMEZONE, ProviderUnavailableError
from app.providers.snapshot_cache import SnapshotCache

NASDAQ = "https://www.nasdaqtrader.com/dynamic/SymDir/"
INDIA = "https://assets.upstox.com/market-quote/instruments/exchange/"
SOURCES = {
    Exchange.NASDAQ: NASDAQ + "nasdaqlisted.txt",
    Exchange.NYSE: NASDAQ + "otherlisted.txt",
    Exchange.NSE: INDIA + "NSE.json.gz",
    Exchange.BSE: INDIA + "BSE.json.gz",
}
SUFFIX = {Exchange.NSE: ".NS", Exchange.BSE: ".BO"}
YAHOO_EXCHANGES = {
    "NMS": Exchange.NASDAQ,
    "NGM": Exchange.NASDAQ,
    "NCM": Exchange.NASDAQ,
    "NYQ": Exchange.NYSE,
    "NSI": Exchange.NSE,
    "BSE": Exchange.BSE,
}
SYMBOL = re.compile(r"[A-Z0-9][A-Z0-9&.-]{0,31}")
_search_cache = SnapshotCache[list[dict]](ttl=300, size=2048, concurrency=4)


def listing(symbol: str, exchange: Exchange, name: str, sector: str | None = None) -> dict:
    symbol = symbol.strip().upper()
    name = " ".join(name.split())
    provider = symbol + SUFFIX[exchange] if exchange in SUFFIX else symbol.replace(".", "-")
    if sector is not None and (not isinstance(sector, str) or "\x00" in sector):
        raise ValueError("Invalid sector")
    if not SYMBOL.fullmatch(symbol) or not SYMBOL.fullmatch(provider) or not name or "\x00" in name:
        raise ValueError("Invalid listing")
    market = Market.IN if exchange in SUFFIX else Market.US
    return dict(
        symbol=symbol,
        exchange=exchange,
        provider_symbol=provider,
        market=market,
        currency=EXPECTED_CURRENCY[market],
        timezone=EXPECTED_TIMEZONE[market],
        name=name[:200],
        sector=sector[:64] if sector else None,
    )


def parse_directory(exchange: Exchange, data: bytes) -> Iterator[dict]:
    if exchange in SUFFIX:
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
            rows = json.loads(stream.read(80_000_000))
        # Exchange equity files also contain bonds, indices, ETFs and derivatives.
        groups = (
            {"EQ", "BE", "BZ", "SM", "ST"}
            if exchange == Exchange.NSE
            else {
                "A",
                "B",
                "T",
                "X",
                "XT",
                "M",
                "MT",
                "Z",
                "P",
            }
        )
        for row in rows:
            if (
                row.get("segment") != f"{exchange}_EQ"
                or row.get("instrument_type") not in groups
                or not (row.get("isin") or "").startswith("INE")
            ):
                continue
            try:
                yield listing(row["trading_symbol"], exchange, row["name"])
            except (ValueError, AttributeError):
                continue
    else:
        text = data.decode("utf-8-sig")
        if "File Creation Time" not in text:
            raise ValueError("Truncated directory")
        for row in csv.DictReader(io.StringIO(text), delimiter="|"):
            if row.get("Test Issue") != "N" or row.get("ETF") != "N":
                continue
            if exchange == Exchange.NYSE and row.get("Exchange") != "N":
                continue
            symbol = row.get("Symbol") or row["ACT Symbol"]
            name = row["Security Name"]
            if re.search(r"\b(warrants?|units?|rights?|preferred|notes?|bonds?)\b", name, re.I):
                continue
            try:
                yield listing(symbol, exchange, name.split(" - ")[0].strip())
            except ValueError:
                continue


def _download(exchange: Exchange) -> list[dict]:
    req = Request(SOURCES[exchange], headers={"User-Agent": "StockResearchAnalyst/1.0"})
    with urlopen(req, timeout=15) as response:
        data = response.read(12_000_000)
    return list(parse_directory(exchange, data))


def _gateway_items(data: dict) -> list[dict]:
    try:
        if not isinstance(data["items"], list):
            raise ValueError
        return [
            listing(row["symbol"], Exchange(row["exchange"]), row["name"], row.get("sector"))
            for row in data["items"]
        ]
    except (KeyError, ValueError, TypeError, AttributeError):
        raise ProviderUnavailableError("Malformed listing data") from None


def directories(settings: Settings) -> Iterator[tuple[str, list[dict]]]:
    if settings.market_data_url:
        rows = []
        seen = set()
        cursor = ""
        while True:
            data = gateway.fetch(settings, "listings", cursor=cursor, limit=2000)
            rows.extend(_gateway_items(data))
            cursor = data.get("next_cursor")
            if cursor is None or cursor == "":
                break
            if not isinstance(cursor, str) or len(cursor) > 2048 or cursor in seen:
                raise ProviderUnavailableError("Invalid listing cursor")
            seen.add(cursor)
        yield "gateway", rows
        return
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {key: pool.submit(_download, key) for key in SOURCES}
        for exchange, job in jobs.items():
            try:
                rows = job.result()
            except (OSError, KeyError, ValueError, TypeError, EOFError, AttributeError):
                rows = []
            yield exchange.value, rows


def discover(settings: Settings, term: str) -> list[dict]:
    def lookup():
        if settings.market_data_url:
            return _gateway_items(gateway.fetch(settings, "search", q=term, limit=20))
        import yfinance as yf

        quotes = yf.Search(term, max_results=20, news_count=0, lists_count=0, timeout=4).quotes
        rows = []
        for quote in quotes:
            exchange = YAHOO_EXCHANGES.get(quote.get("exchange"))
            if exchange is None or quote.get("quoteType") != "EQUITY":
                continue
            suffix = SUFFIX.get(exchange, "")
            raw = quote["symbol"]
            if not raw.endswith(suffix):
                continue
            try:
                name = quote.get("longname") or quote.get("shortname")
                row = listing(raw.removesuffix(suffix), exchange, name, quote.get("sector"))
                if row["provider_symbol"] == raw:
                    rows.append(row)
            except (ValueError, AttributeError):
                continue
        return rows

    try:
        return _search_cache.get((settings.market_data_url, term.upper()), lookup)
    except Exception as exc:
        raise ProviderUnavailableError("Listing search temporarily unavailable") from exc
