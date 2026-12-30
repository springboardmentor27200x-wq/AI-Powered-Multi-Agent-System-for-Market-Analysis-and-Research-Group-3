from app.services.alerts import is_met
from tests.conftest import register
from tests.test_research_api import rclient  # noqa: F401  (fixture)


def test_conditions():
    assert is_met("price_above", 100, 100, 90) and not is_met("price_above", 101, 100, 90)
    assert is_met("price_below", 100, 99, 90)
    assert is_met("rise_pct", 10, 110, 100) and not is_met("rise_pct", 1, 99, 100)
    assert is_met("fall_pct", 5, 95, 100)


def test_api_flow_and_ownership(rclient):
    owner, other = register(rclient), register(rclient, "b@example.com")
    body = {"ticker": "TCS.NS", "condition": "price_above", "threshold": 0.01}
    assert rclient.post("/api/alerts", json=body, headers=owner).status_code == 422
    rclient.post("/api/saved", json={"ticker": "TCS", "market": "NSE"}, headers=owner)
    rule = rclient.post("/api/alerts", json=body, headers=owner).json()
    assert rclient.post("/api/alerts", json=body, headers=owner).status_code == 409
    assert rclient.delete(f"/api/alerts/{rule['id']}", headers=other).status_code == 404
    assert rclient.post("/api/alerts/check", headers=other).json()["checked"] == 0
    assert rclient.post("/api/alerts/check", headers=owner).json()["triggered"] == 1
    assert rclient.post("/api/alerts/check", headers=owner).json()["triggered"] == 0
    assert len(rclient.get("/api/alerts/events", headers=owner).json()) == 1
    assert rclient.get("/api/alerts/events", headers=other).json() == []
    rclient.delete("/api/saved/TCS.NS", headers=owner)
    assert rclient.get("/api/alerts", headers=owner).json() == []
