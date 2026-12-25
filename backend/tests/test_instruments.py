def test_search_by_symbol_prefix(auth_client, seeded):
    response = auth_client.get("/api/instruments/search", params={"q": "rel"})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    first = body["items"][0]
    assert first["symbol"] == "RELIANCE"
    assert first["display"] == "RELIANCE \u00b7 NSE \u00b7 INR"
    assert first["currency"] == "INR"


def test_search_matches_company_name(auth_client, seeded):
    body = auth_client.get("/api/instruments/search", params={"q": "Tata"}).json()
    symbols = {item["symbol"] for item in body["items"]}
    assert "TCS" in symbols
    assert "TATASTEEL" in symbols


def test_search_filters_by_market(auth_client, seeded):
    body = auth_client.get(
        "/api/instruments/search", params={"q": "a", "market": "US", "limit": 25}
    ).json()
    assert body["items"]
    assert {item["market"] for item in body["items"]} == {"US"}


def test_market_preference_prioritizes_similar_matches_without_hiding_exact_tickers(
    auth_client, seeded
):
    def search(term, **params):
        return auth_client.get(
            "/api/instruments/search", params={"q": term, **params}
        ).json()["items"]

    assert search("a", limit=1)[0]["market"] == "US"
    changes = {"market_pref": "IN", "default_period": "5Y"}
    assert auth_client.patch("/api/auth/me", json=changes).status_code == 200
    assert auth_client.get("/api/auth/me").json()["default_period"] == "5Y"
    assert search("a", limit=1)[0]["market"] == "IN"
    assert search("a", market="US")[0]["market"] == "US"
    assert search("v", limit=1)[0]["symbol"] == "V"


def test_search_requires_query(auth_client, seeded):
    response = auth_client.get("/api/instruments/search")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_search_limit_is_bounded(auth_client, seeded):
    response = auth_client.get("/api/instruments/search", params={"q": "a", "limit": 26})
    assert response.status_code == 422
    body = auth_client.get("/api/instruments/search", params={"q": "a", "limit": 3}).json()
    assert len(body["items"]) <= 3


def test_instrument_detail(auth_client, seeded):
    found = auth_client.get("/api/instruments/search", params={"q": "AAPL"}).json()["items"][0]
    response = auth_client.get(f"/api/instruments/{found['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["provider_symbol"] == "AAPL"
    assert body["timezone"] == "America/New_York"
    assert body["exchange"] == "NASDAQ"


def test_instrument_detail_missing(auth_client):
    response = auth_client.get("/api/instruments/424242")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "instrument_not_found"


def test_universe_has_fifty_instruments(db_session, seeded):
    from app.models import Instrument

    assert db_session.query(Instrument).count() == 50


def test_instrument_endpoints_require_authentication(client, seeded):
    assert client.get("/api/instruments/search", params={"q": "AAPL"}).status_code == 401
    assert client.get("/api/instruments/1").status_code == 401
    assert client.get("/api/instruments/1/sector-peers").status_code == 401


def test_sector_peers_orders_same_market_first_and_excludes_inactive(auth_client, seeded):
    from app.models import Instrument
    from tests.conftest import instrument_id

    aapl_id = instrument_id(seeded, "AAPL", "NASDAQ")
    intc = seeded.get(Instrument, instrument_id(seeded, "INTC", "NASDAQ"))
    assert intc is not None
    intc.is_active = False
    seeded.commit()

    response = auth_client.get(f"/api/instruments/{aapl_id}/sector-peers")
    assert response.status_code == 200
    body = response.json()
    assert body["instrument_id"] == aapl_id
    assert body["sector"] == "Information Technology"

    symbols = [peer["symbol"] for peer in body["peers"]]
    assert "AAPL" not in symbols
    assert "INTC" not in symbols
    assert symbols == ["AMD", "CSCO", "MSFT", "NVDA", "HCLTECH", "INFY", "TCS", "WIPRO"]


def test_sector_peers_in_market_first_and_missing_or_null_sector(auth_client, seeded):
    from app.models import Instrument
    from tests.conftest import instrument_id

    tcs_id = instrument_id(seeded, "TCS", "NSE")
    tcs_body = auth_client.get(f"/api/instruments/{tcs_id}/sector-peers").json()
    tcs_symbols = [peer["symbol"] for peer in tcs_body["peers"]]
    assert tcs_symbols[:3] == ["HCLTECH", "INFY", "WIPRO"]
    assert "TCS" not in tcs_symbols

    xom = seeded.get(Instrument, instrument_id(seeded, "XOM", "NYSE"))
    assert xom is not None
    xom.sector = None
    seeded.commit()
    no_sector = auth_client.get(f"/api/instruments/{xom.id}/sector-peers")
    assert no_sector.status_code == 200
    assert no_sector.json() == {"instrument_id": xom.id, "sector": None, "peers": []}

    missing = auth_client.get("/api/instruments/999999/sector-peers")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "instrument_not_found"
