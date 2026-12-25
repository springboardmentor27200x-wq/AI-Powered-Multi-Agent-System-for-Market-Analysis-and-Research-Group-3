import json
from urllib.error import HTTPError
from xml.etree import ElementTree

import pytest

from app import cli
from app.providers.news import DEMO_CAPTURE
from app.services import news


@pytest.mark.parametrize(("symbol", "label"), [("AAPL", "positive"), ("RELIANCE", "negative")])
def test_news_demo(seeded, capsys, symbol, label):
    assert cli.main(["news", symbol]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "success"
    (article,) = data["articles"]
    assert article["sentiment"] == label
    assert data["sources"] == [article["source"]]
    assert article["source"]["publisher"] == "Synthetic demo newsroom"
    assert article["source"]["published_at"]


def test_no_future_headlines(seeded, capsys):
    assert cli.main(["news", "AAPL", "--as-of", "2026-11-01"]) == 2
    assert json.loads(capsys.readouterr().out)["articles"] == []


def test_incomplete_duplicate_and_mixed_news(seeded, capsys, monkeypatch):
    def item(url, timestamp):
        node = ElementTree.Element("item")
        for key, value in {
            "title": "AAPL beats estimates but cuts guidance - Example",
            "source": "Example",
            "pubDate": timestamp,
            "link": url,
        }.items():
            ElementTree.SubElement(node, key).text = value
        return node

    date = "Mon, 09 Nov 2026 12:00:00 GMT"
    items = [
        item("https://example.org/a", date),
        item("https://example.org/b", date),
        item("https://example.org/c", "bad"),
    ]
    monkeypatch.setattr(news, "fetch_feed", lambda *args: (items, DEMO_CAPTURE))
    assert cli.main(["news", "AAPL"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == "partial"
    assert [a["sentiment"] for a in data["articles"]] == ["neutral"]
    assert "Skipped 1" in data["limitations"][0]


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (TimeoutError("timed out"), "timed out"),
        (
            HTTPError("https://example.org", 429, "Too Many Requests", None, None),
            "limiting requests",
        ),
    ],
)
def test_unreachable_feed(seeded, capsys, monkeypatch, error, message):
    def fail(*_):
        raise error

    monkeypatch.setattr(news, "fetch_feed", fail)
    assert cli.main(["news", "AAPL"]) == 2
    assert message in json.loads(capsys.readouterr().out)["limitations"][0]


def test_official_atom_survives_news_outage_and_preserves_update_date(seeded, app_settings,
                                                                     monkeypatch):
    from datetime import date

    from app.models import Instrument
    from app.providers import news as provider
    from tests.conftest import instrument_id

    xml = """<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Acquisition announced</title>
        <updated>2025-10-01T11:00:00Z</updated>
        <link rel="enclosure" href="https://example.org/photo.jpg" />
        <link href="https://www.apple.com/newsroom/example/" />
        <content>The company completed the purchase on Tuesday.</content></entry></feed>"""
    monkeypatch.setattr(provider, "download", lambda url: ElementTree.fromstring(xml))

    def down(*args):
        raise TimeoutError("timeout")

    monkeypatch.setattr(news, "fetch_feed", down)
    stock = seeded.get(Instrument, instrument_id(seeded, "AAPL", "NASDAQ"))
    settings = app_settings.model_copy(update={"provider_mode": "live"})
    result = news.analyze(stock, settings, date(2025, 10, 2))
    assert result.status == "partial"
    item, = result.articles
    assert item.event_type == "acquisition" and item.official
    assert item.summary == "The company completed the purchase on Tuesday."
    assert item.source.published_at is None and item.source.updated_at.day == 1
    assert str(item.source.url) == "https://www.apple.com/newsroom/example/"
    assert not news.analyze(stock, settings, date(2025, 9, 30)).articles


@pytest.mark.parametrize(("title", "expected"), [
    ("Apple failed to beat estimates", ("neutral", True)),
    ("Apple may beat estimates", ("neutral", True)),
    ("Apple profit fell in May", ("negative", False)),
    ("Apple revenue rose in May", ("positive", False)),
    ("Apple beat estimates but cut guidance", ("neutral", True)),
    ("Apple shares surge as revenue rises", ("positive", False)),
    ("Apple wins contract and raises outlook", ("positive", False)),
    ("Apple announces share buyback and dividend hike", ("positive", False)),
    ("Apple faces antitrust probe and job cuts", ("negative", False)),
    ("Apple stock tumbles after weak demand", ("negative", False)),
    ("Apple reports loss and lowers forecast", ("negative", False)),
    ("Apple is unlikely to beat estimates", ("neutral", True)),
    ("Apple unable to raise guidance", ("neutral", True)),
    ("Apple reported no profit growth", ("neutral", True)),
    ("Apple reportedly weighs potential acquisition", ("neutral", True)),
    ("Apple could face regulatory review", ("neutral", True)),
])
def test_sentiment_distinguishes_reported_events_and_uncertainty(title, expected):
    assert news.sentiment_of(title) == expected
