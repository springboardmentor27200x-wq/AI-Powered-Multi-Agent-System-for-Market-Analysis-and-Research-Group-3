"""Fetch a bounded RSS snapshot from a ticker/company search or a test fixture."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree

from app.config import Settings
from app.models import Instrument, Period
from app.providers.base import InstrumentRef, ProviderUnavailableError
from app.providers.feed_contracts import NewsResponse
from app.providers.snapshot_cache import SnapshotCache

MAX_BYTES = 2_000_000
_FEEDS = SnapshotCache[tuple[list[ElementTree.Element], datetime]](ttl=300, size=32, concurrency=4)
DEMO_CAPTURE = datetime(2026, 11, 10, 12, tzinfo=UTC)
APPLE_NEWSROOM = "https://www.apple.com/newsroom/rss-feed.rss"


@dataclass
class Story:
    title: str
    publisher: str
    url: str | None
    published: str
    excerpt: str = ""
    updated: str = ""
    official: bool = False


_LICENSED = SnapshotCache[NewsResponse](ttl=300, size=64, concurrency=4)


def fetch_licensed_news(
    ref: InstrumentRef,
    settings: Settings,
    cutoff: date,
    period: Period,
) -> list[tuple[Story, datetime]]:
    from app.providers.gateway import fetch

    def load():
        raw = fetch(
            settings,
            "news",
            symbol=ref.provider_symbol,
            exchange=ref.exchange,
            as_of=cutoff.isoformat(),
            period=period.value,
        )
        data = NewsResponse.model_validate(raw)
        data.check_listing(ref)
        return data

    response = _LICENSED.get((str(settings.market_data_url), ref, cutoff, period), load)
    stories = []
    for article in response.items:
        src = article.source
        story = Story(
            title=src.title,
            publisher=src.publisher,
            url=str(src.url),
            published=src.published_at.isoformat() if src.published_at else "",
            updated=src.updated_at.isoformat() if src.updated_at else "",
            excerpt=article.excerpt,
            official=article.official,
        )
        stories.append((story, src.retrieved_at))
    return stories


def read_xml(payload: bytes):
    if len(payload) > MAX_BYTES or b"<!ENTITY" in payload.upper():
        raise ProviderUnavailableError("Unsupported feed payload")
    return ElementTree.fromstring(payload)


def download(url: str):
    request = Request(url, headers={"User-Agent": "StockResearchAnalyst/1.0"})
    with urlopen(request, timeout=12) as response:
        return read_xml(response.read(MAX_BYTES + 1))


_ANNOUNCEMENTS = SnapshotCache[tuple[list[Story], datetime]](ttl=600, size=1, concurrency=1)


def fetch_apple_announcements():
    return _ANNOUNCEMENTS.get(APPLE_NEWSROOM, _read_apple_feed)


def _read_apple_feed():
    feed = download(APPLE_NEWSROOM)
    atom = {"a": "http://www.w3.org/2005/Atom"}
    if feed.tag != "{http://www.w3.org/2005/Atom}feed":
        raise ProviderUnavailableError("Apple Newsroom returned an invalid Atom feed")
    stories = []
    for entry in feed.findall("a:entry", atom):
        url = next(
            (
                link.get("href")
                for link in entry.findall("a:link", atom)
                if link.get("rel", "alternate") == "alternate"
            ),
            None,
        )
        stories.append(
            Story(
                title=entry.findtext("a:title", "", atom).strip(),
                publisher="Apple Newsroom",
                url=url,
                published=entry.findtext("a:published", "", atom),
                updated=entry.findtext("a:updated", "", atom),
                excerpt=entry.findtext("a:content", "", atom),
                official=True,
            )
        )
    return stories, datetime.now(UTC)


def fetch_feed(instrument: Instrument, settings: Settings):
    if settings.provider_mode == "recorded":
        if settings.environment != "test":
            raise ProviderUnavailableError("Recorded headlines are restricted to tests.")
        path = Path(settings.fixtures_dir) / "news.xml"
        return _feed_items(read_xml(path.read_bytes())), DEMO_CAPTURE
    else:
        country = "IN" if instrument.market.value == "IN" else "US"
        params = urlencode(
            {
                "q": f'"{instrument.name}" OR "{instrument.symbol}" stock',
                "hl": "en",
                "gl": country,
                "ceid": f"{country}:en",
            }
        )
        url = f"https://news.google.com/rss/search?{params}"
        return _FEEDS.get(url, lambda: (_feed_items(download(url)), datetime.now(UTC)))


def _feed_items(root: ElementTree.Element) -> list[ElementTree.Element]:
    channel = root.find("channel")
    if channel is None:
        raise ProviderUnavailableError("Provider returned an invalid RSS feed")
    return channel.findall("item")
