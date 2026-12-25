"""Source-linked headline digests with deterministic sentiment labels."""

import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError
from xml.etree.ElementTree import ParseError

from pydantic import ValidationError

from app.config import Settings
from app.models import Instrument, Period
from app.providers.base import ProviderUnavailableError
from app.providers.news import (
    DEMO_CAPTURE,
    Story,
    fetch_apple_announcements,
    fetch_feed,
    fetch_licensed_news,
)
from app.providers.snapshot_cache import ProviderThrottled
from app.schemas.agents import AnalysisInput, NewsItem, NewsResult, Source
from app.services.ingestion import instrument_ref

POSITIVE = re.compile(
    r"\b(?:"
    r"beat(?:s)? estimates|"
    r"top(?:s|ped)? estimates|"
    r"exceed(?:s|ed)? expectations?|"
    r"profit (?:rises|rose|growth|increases|increased)|"
    r"rais(?:e|es|ed) (?:guidance|outlook|forecast)|"
    r"surges?|surged|soars?|soared|jumps?|jumped|rall(?:y|ies|ied)|"
    r"record (?:revenue|profit|earnings)|"
    r"revenue (?:rise|rises|rose|grow|grows|grew|climb|climbs|climbed|"
    r"increase|increases|increased)|"
    r"earnings (?:beat|rise|rose|grow|grew|jump|jumped)|"
    r"strong (?:growth|demand|results|quarter)|"
    r"outperforms?|outperformed|"
    r"upgrad(?:e|es|ed)|"
    r"dividend (?:hike|increase|boost)|"
    r"share (?:buyback|repurchase)|"
    r"(?:win|wins|won) (?:contract|order)|"
    r"regulatory approval|approved|"
    r"margin (?:expand|expands|expanded|improve|improves|improved)"
    r")\b",
    re.I,
)
NEGATIVE = re.compile(
    r"\b(?:"
    r"miss(?:es|ed)? estimates|"
    r"miss(?:es|ed)? expectations?|"
    r"(?:fall|falls|fell) short|"
    r"profit (?:fall|falls|fell|decline|declines|declined)|"
    r"cut(?:s)? guidance|"
    r"lower(?:s|ed)? (?:guidance|outlook|forecast)|"
    r"plunges?|plunged|tumbles?|tumbled|slumps?|slumped|sinks?|sank|slides?|slid|"
    r"revenue (?:fall|falls|fell|drop|drops|dropped|decline|declines|declined|"
    r"shrink|shrinks|shrank)|"
    r"earnings (?:miss|missed|fall|fell|drop|dropped|decline|declined)|"
    r"weak (?:demand|results|quarter|outlook)|"
    r"downgrad(?:e|es|ed)|"
    r"layoffs?|job cuts?|"
    r"lawsuit|sued|"
    r"antitrust (?:probe|investigation|fine)|fined|"
    r"recall|"
    r"net loss|reports? loss|reported loss|loss widens|loss widened|"
    r"cuts? dividend|suspends? dividend|suspended dividend|"
    r"warns? on|warned on|"
    r"margin (?:shrink|shrinks|shrank|contract|contracts|contracted)"
    r")\b",
    re.I,
)


EVENTS = {
    "guidance": (
        r"guidance|outlook|forecast",
        "Guidance describes management’s expectations for future results.",
    ),
    "earnings": (
        r"earnings|profit|quarterly results|estimates",
        "Earnings updates provide evidence about recent profitability.",
    ),
    "acquisition": (
        r"acqui[rs]|merger|takeover",
        "A deal can change the company's assets and funding needs.",
    ),
    "regulatory": (
        r"regulat|antitrust|lawsuit|investigation",
        "Regulatory developments can affect operating costs or market access.",
    ),
}
UNCERTAIN = re.compile(
    r"\b(?:"
    r"rumou?rs?|reportedly|unconfirmed|"
    r"(?:may|might|could)\s+(?:beat|miss|rise|rose|fall|fell|cut|raise|acquire|surge|drop|"
    r"decline|announce|launch|face|seek|warn|report|buy|sell)|"
    r"considering|weighs|speculation|potential"
    r")\b",
    re.I,
)
NEGATED = re.compile(
    r"\b(?:not|never|fail(?:s|ed)? to|didn['’]t|no|unlikely to|unable to)\s+$", re.I
)


def sentiment_of(title: str) -> tuple[str, bool]:
    directions = set()
    for phrases, direction in ((POSITIVE, 1), (NEGATIVE, -1)):
        for match in phrases.finditer(title):
            if NEGATED.search(title[: match.start()]):
                return "neutral", True
            directions.add(direction)
    if len(directions) == 1 and not UNCERTAIN.search(title):
        return ("positive" if 1 in directions else "negative"), False
    return "neutral", len(directions) > 1 or bool(UNCERTAIN.search(title))


def listing_pattern(instrument: Instrument):
    name = re.sub(
        r"\s+(inc\.?|corp\.?|corporation|ltd\.?|limited)$", "", instrument.name, flags=re.I
    )
    return re.compile(
        r"(?<!\w)(?:" + re.escape(name) + "|" + re.escape(instrument.symbol) + r")(?!\w)", re.I
    )


def analyze(
    instrument: Instrument,
    settings: Settings,
    as_of: date | None = None,
    period: Period = Period.Y1,
    *,
    raise_transient: bool = False,
) -> NewsResult:
    cutoff = as_of or (
        DEMO_CAPTURE.date()
        if settings.provider_mode == "recorded" and settings.environment == "test"
        else datetime.now(UTC).date()
    )
    request = AnalysisInput(instrument=instrument_ref(instrument), as_of=cutoff, period=period)
    pattern = listing_pattern(instrument)
    since = cutoff - timedelta(days={"1Y": 365, "2Y": 730, "5Y": 1826}[period.value])
    articles = []
    skipped = 0
    seen_urls = set()
    seen_titles = set()
    limitations = []
    feed_error = None
    stories = []
    licensed = settings.provider_mode == "live" and getattr(settings, "market_data_url", None)
    items = []
    try:
        if licensed:
            stories = fetch_licensed_news(request.instrument, settings, cutoff, period)
        else:
            items, retrieved = fetch_feed(instrument, settings)
    except (OSError, ValueError, ParseError, ProviderUnavailableError) as exc:
        feed_error = exc
        if isinstance(exc, ProviderThrottled) or (isinstance(exc, HTTPError) and exc.code == 429):
            limitations.append("The news feed is limiting requests. Check again in a few minutes.")
        elif isinstance(exc, TimeoutError):
            limitations.append("The news feed timed out. Please try again later.")
        else:
            limitations.append("The news feed is unavailable or returned invalid data.")
    for item in items:
        publisher = (item.findtext("source") or "").strip()
        headline = (item.findtext("title") or "").strip().removesuffix(f" - {publisher}").strip()
        if not pattern.search(headline):
            continue
        excerpt = (item.findtext("description") or "").strip()
        # Aggregators often supply HTML link lists instead of a story abstract.
        if "<" in excerpt or excerpt == headline:
            excerpt = ""
        story = Story(
            headline,
            publisher,
            item.findtext("link"),
            item.findtext("pubDate") or "",
            excerpt=excerpt,
        )
        stories.append((story, retrieved))
    if not licensed and settings.provider_mode == "live" and instrument.provider_symbol == "AAPL":
        try:
            announcements, stamp = fetch_apple_announcements()
            stories.extend((story, stamp) for story in announcements)
        except (OSError, ValueError, ParseError, ProviderUnavailableError):
            limitations.append("Apple Newsroom is temporarily unavailable.")
    if (
        raise_transient
        and settings.provider_mode == "live"
        and not stories
        and isinstance(feed_error, (OSError, ProviderUnavailableError))
        and not isinstance(feed_error, ProviderThrottled)
    ):
        raise ProviderUnavailableError("News feed retrieval failed") from feed_error
    for story, retrieved in sorted(stories, key=lambda entry: not entry[0].official):
        headline = story.title
        try:
            published = updated = None
            if story.official or licensed:
                if story.published:
                    published = datetime.fromisoformat(story.published)
                if story.updated:
                    updated = datetime.fromisoformat(story.updated)
            else:
                published = parsedate_to_datetime(story.published)
            stamp = updated or published
            if not headline or not story.publisher or stamp is None or stamp.tzinfo is None:
                raise ValueError("Missing source metadata")
            if not since <= stamp.astimezone(UTC).date() <= cutoff or stamp > retrieved:
                continue
            if published and (published.tzinfo is None or published > stamp):
                raise ValueError("Invalid publication date")
            source = Source(
                title=headline,
                publisher=story.publisher,
                url=story.url,
                published_at=published,
                updated_at=updated,
                retrieved_at=retrieved,
            )
        except (ValueError, TypeError, OverflowError, ValidationError):
            skipped += 1
            continue
        key = " ".join(headline.casefold().split())
        if source.url in seen_urls or key in seen_titles:
            continue
        seen_urls.add(source.url)
        seen_titles.add(key)
        sentiment, uncertain = sentiment_of(headline)
        excerpt = " ".join(story.excerpt.split())
        event = next(
            (key for key, (terms, _) in EVENTS.items() if re.search(terms, headline, re.I)), "other"
        )
        summary = excerpt or headline
        context = EVENTS[event][1] if event in EVENTS else None
        if uncertain:
            limitations.append(f"Uncertain or mixed wording in “{headline}”.")
        articles.append(
            NewsItem(
                summary=summary,
                sentiment=sentiment,
                source=source,
                event_type=event,
                context=context,
                official=story.official,
            )
        )
    articles.sort(key=lambda a: a.source.updated_at or a.source.published_at, reverse=True)
    if len(articles) > 20:
        articles = articles[:20]
        limitations.append("Showing the 20 most recent matching items in the feed.")
    same_day = {}
    for article in articles:
        if article.event_type != "other" and article.sentiment != "neutral":
            day = (article.source.updated_at or article.source.published_at).date()
            same_day.setdefault((day, article.event_type), set()).add(article.sentiment)
    for (day, event), labels in same_day.items():
        if len(labels) > 1:
            limitations.append(f"{day}: {event} headlines differ in tone; check both sources.")
    if skipped:
        limitations.insert(0, f"Skipped {skipped} relevant items with incomplete source metadata.")
    if not articles and not limitations:
        limitations.append("No matching dated headlines in the available feed snapshot.")
    findings = []
    if articles:
        counts = Counter(article.event_type for article in articles)
        events = ", ".join(f"{count} {event}" for event, count in counts.most_common())
        findings.append(f"{len(articles)} dated items in the available feed ({events}).")
    status = "unavailable" if not articles else "partial" if limitations else "success"
    return NewsResult(
        agent="news",
        request=request,
        status=status,
        articles=articles,
        sources=[a.source for a in articles],
        limitations=limitations,
        findings=findings,
    )
