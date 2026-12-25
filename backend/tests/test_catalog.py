import gzip
import json

import pytest
from sqlalchemy import select

from app.models import Exchange, Instrument, Market
from app.providers import listings
from app.providers.base import ProviderUnavailableError
from app.providers.listings import listing, parse_directory
from app.services import catalog


def test_directory_filters_non_equities_and_maps_share_classes():
    raw = (
        b"ACT Symbol|Security Name|Exchange|Test Issue|ETF\n"
        b"BRK.B|Berkshire Hathaway|N|N|N\n"
        b"W|Company Warrants|N|N|N\n"
        b"XX|Test|N|Y|N\n"
        b"YY|Fund|N|N|Y\n"
        b"ZZ|Other|A|N|N\n"
    )
    with pytest.raises(ValueError, match="Truncated"):
        list(parse_directory(Exchange.NYSE, raw))
    rows = list(parse_directory(Exchange.NYSE, raw + b"File Creation Time: 20260101"))
    assert [r["provider_symbol"] for r in rows] == ["BRK-B"]


@pytest.mark.parametrize(
    ("exchange", "group", "suffix"), [(Exchange.NSE, "EQ", ".NS"), (Exchange.BSE, "A", ".BO")]
)
def test_india_directory_filters(exchange, group, suffix):
    row = dict(
        segment=f"{exchange}_EQ",
        instrument_type=group,
        isin="INE123",
        trading_symbol="M&M",
        name="Mahindra",
    )
    raw = gzip.compress(
        json.dumps(
            [
                row,
                dict(row, segment="NSE_FO"),
                dict(row, isin="INF1"),
                dict(row, instrument_type="XX"),
            ]
        ).encode()
    )
    rows = list(parse_directory(exchange, raw))
    assert [r["provider_symbol"] for r in rows] == ["M&M" + suffix]


def test_directory_refresh_keeps_ids_and_retains_good_data(db_session, app_settings, monkeypatch):
    rows = [listing(f"STK{i}", Exchange.NSE, f"Company {i}") for i in range(100)]
    monkeypatch.setattr(catalog, "directories", lambda _: [("NSE", rows)])

    def sync():
        return catalog.sync_catalog(db_session, app_settings)["NSE"]

    assert sync() == 100
    first = db_session.scalar(select(Instrument).where(Instrument.symbol == "STK0"))
    original_id = first.id
    all_rows = list(rows)
    rows.clear()
    assert sync() == 0
    rows.extend(all_rows[:15])
    assert sync() == 0
    db_session.expire_all()
    assert first.is_active
    rows[:] = all_rows[1:]
    assert sync() == 99
    db_session.expire_all()
    assert not first.is_active
    rows.extend([dict(all_rows[0], name="Renamed")] * 2)
    assert sync() == 100
    db_session.expire_all()
    assert first.id == original_id and first.name == "Renamed" and first.is_active


def test_search_beyond_first_fifty_and_escaped_terms(auth_client, db_session):
    rows = [listing(f"STK{i}", Exchange.NSE, f"Company {i}") for i in range(110)]
    catalog.save_listings(db_session, rows + [listing("STK109", Exchange.BSE, "Other")])

    def search(term):
        return auth_client.get("/api/instruments/search", params={"q": term}).json()

    assert search("company")["total"] == 110
    assert search("stk109.ns")["items"][0]["exchange"] == "NSE"
    assert search("stk109.bo")["items"][0]["exchange"] == "BSE"
    for term in ("%", "_"):
        assert search(term)["total"] == 0


def test_discovery_persists_on_miss_and_distinguishes_outage(app_settings, db_session, monkeypatch):
    settings = app_settings.model_copy(update={"provider_mode": "live"})
    calls = []

    def discover(_, term):
        calls.append(term)
        if term == "NONE":
            return []
        if term == "OUTAGE":
            raise ProviderUnavailableError()
        return [listing("SHOP", Exchange.NASDAQ, "Shopify")]

    monkeypatch.setattr(catalog, "discover", discover)

    def search(q):
        return catalog.search(db_session, settings, q, None, Market.US, 10, 1)

    match = search("SHOP").items[0]
    assert search("Shopify").items[0].id == match.id
    assert not search("NONE").provider_unavailable
    assert search("OUTAGE").provider_unavailable
    assert calls == ["SHOP", "NONE", "OUTAGE"]


def test_gateway_pagination_and_cycle_guard(app_settings, monkeypatch):
    settings = app_settings.model_copy(update={"market_data_url": "https://example.org"})
    item = {"symbol": "SHOP", "name": "Shopify", "exchange": "NASDAQ"}
    responses = iter(
        [
            {"items": [item], "next_cursor": "p2"},
            {"items": [dict(item, symbol="ABC")]},
        ]
    )
    monkeypatch.setattr(listings.gateway, "fetch", lambda *a, **kw: next(responses))
    [(source, rows)] = listings.directories(settings)
    assert source == "gateway"
    assert [r["symbol"] for r in rows] == ["SHOP", "ABC"]
    responses = iter([{"items": [], "next_cursor": "p2"}] * 2)
    with pytest.raises(ProviderUnavailableError):
        list(listings.directories(settings))


def test_public_cache_keys_include_preference_market_and_limit(app_settings, db_session):
    settings = app_settings.model_copy(
        update={"environment": "development", "provider_mode": "live"}
    )
    catalog.save_listings(
        db_session,
        [
            listing("ABCD", Exchange.NYSE, "ABC"),
            listing("ABCD", Exchange.NSE, "ABC India"),
        ],
    )

    def search(preferred, market=None, limit=1):
        return catalog.search(db_session, settings, "ABC", market, preferred, limit, 1)

    assert search(Market.US).items[0].market == Market.US
    assert search(Market.IN).items[0].market == Market.IN
    assert search(Market.IN, Market.US).items[0].market == Market.US
    assert len(search(Market.IN, limit=2).items) == 2
