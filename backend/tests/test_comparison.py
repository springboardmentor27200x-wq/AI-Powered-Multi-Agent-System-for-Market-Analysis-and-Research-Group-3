from app.services.comparison import compare, profile
from tests.conftest import register
from tests.test_research_api import new_task, rclient  # noqa: F401  (fixture)


def _p(ticker, currency, year, roe):
    metrics = [{"name": "revenue", "label": "Revenue", "unit": "currency", "value": f"5 {currency}", "value_raw": 5},
               {"name": "roe", "label": "ROE", "unit": "%", "value": f"{roe}", "value_raw": roe}]
    return profile({"ticker": ticker, "period": "1y", "sections": [{"id": "fundamental", "metrics": metrics}]}, year)


def test_compatibility_and_missing_values():
    s = compare([_p("A", "INR", 2025, 0.2), _p("B", "USD", 2024, None)])["sections"][0]
    revenue, roe = s["rows"]
    assert revenue["comparable"] is False and revenue["note"] is None
    assert roe["values"][1]["display"] is None and roe["note"] is None
    assert "Fiscal years differ" in s["warnings"][0]


def test_api_validation_and_ownership(rclient):
    owner = register(rclient)
    ids = []
    for ticker in ("TCS", "INFY"):
        r = rclient.post("/api/tasks", json={"ticker": ticker, "market": "NSE", "period": "1y"}, headers=owner)
        ids.append(r.json()["task_id"])
        rclient.post(f"/api/tasks/{ids[-1]}/research", json={}, headers=owner)
    post = lambda body, h: rclient.post("/api/comparison", json={"task_ids": body}, headers=h).status_code
    assert post(ids, owner) == 200
    assert post(ids[:1], owner) == 422 and post([ids[0], ids[0]], owner) == 422
    assert post(ids, register(rclient, "b@example.com")) == 404
