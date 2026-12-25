from tests.conftest import instrument_id


def test_brief_combines_specialist_results(auth_client, seeded):
    iid = instrument_id(seeded, "RELIANCE")
    response = auth_client.post(f"/api/instruments/{iid}/research", params={"period": "1Y"})

    assert response.status_code == 200
    brief = response.json()
    assert brief["mode"] == "recorded"
    assert brief["fundamentals"]["fiscal_year_end"] == "2025-03-31"
    assert brief["fundamentals"]["ratios"]["revenue_growth"] == 0.2
    assert brief["technical"]["latest"]["macd"] is not None
    assert brief["technical"]["request"]["period"] == "1Y"
    assert "indicators" not in brief["technical"]
    assert brief["news"]["articles"][0]["source"]["published_at"]
    assert brief["news"]["articles"][0]["sentiment"] == "negative"
    assert brief["risk"]["maximum_drawdown"] < 0
    assert any("Diverging signals: fundamental" in text for text in brief["risk"]["findings"])


def test_brief_keeps_unavailable_sections(auth_client, seeded):
    iid = instrument_id(seeded, "NVDA", "NASDAQ")
    response = auth_client.post(f"/api/instruments/{iid}/research")

    assert response.status_code == 200
    brief = response.json()
    for section in ("fundamentals", "technical", "news", "risk"):
        assert brief[section]["status"] == "unavailable"
        assert brief[section]["limitations"]


def test_brief_requires_authentication_and_valid_instrument(client, auth_client, seeded):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    url = f"/api/instruments/{iid}/research"

    assert auth_client.post(url, params={"period": "7D"}).status_code == 422
    assert auth_client.post("/api/instruments/999999/research").status_code == 404
    client.cookies.clear()
    assert client.post(url).status_code == 401


def test_brief_explains_technical_news_and_stress_scenario(auth_client, seeded):
    iid = instrument_id(seeded, "AAPL", "NASDAQ")
    brief = auth_client.post(f"/api/instruments/{iid}/research").json()
    assert brief["price_source"] == "recorded"
    assert brief["technical"]["annualized_volatility"] == brief["risk"]["annualized_volatility"]
    assert any("trend on" in text for text in brief["technical"]["findings"])
    item, = brief["news"]["articles"]
    assert item["event_type"] == "earnings" and item["summary"] != item["source"]["title"]
    risk = brief["risk"]
    bars = auth_client.get(f"/api/instruments/{iid}/prices").json()["bars"]
    stressed = bars[-1]["adj_close"] * (1 + risk["maximum_drawdown"])
    assert any(f"{stressed:.2f} USD" in text for text in risk["findings"])
