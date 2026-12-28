import os

# Use a throw-away DB so tests never touch your real stock_research_v2.db.
# This MUST be set before `import main`.
os.environ["DATABASE_URL"] = "sqlite:///./test_m3.db"

from unittest.mock import patch

from fastapi.testclient import TestClient

import main as main_mod
import multi_agent_graph as graph_mod

MOCK_FUND = {
    "status": "success",
    "label": "strong",
    "summary": "Fundamentals look strong based on 9 calculated metrics (rule-based scoring, score=3).",
    "metrics": {"eps": 19.15, "pe ratio": 14.26, "roe pct": 44.29, "net margin pct": 50.03},
    "insights": ["Healthy net margin (50.03%).", "Revenue grew 24.7% year over year."],
    "limitations": ["Peer comparison is not included in this version (needs a peer dataset)."],
}

MOCK_TECH = {
    "status": "success",
    "label": "sideways",
    "summary": "Technical indicators show a sideways (score=0).",
    "metrics": {
        "last close": 273.1,
        "sma 20": 283.05,
        "rsi 14": 44.18,
        "macd": -12.07,
        "volatility annual pct": 33.68,
        "max drawdown pct": -34.11,
    },
    "insights": ["MACD is above its signal line (bullish momentum)."],
    "limitations": ["Indicators describe historical conditions and are not predictions."],
}

MOCK_NEWS = {
    "status": "success",
    "label": "neutral",
    "summary": "5 recent articles: 0 positive, 0 negative, 5 neutral. Overall: neutral.",
    "counts": {"articles": 5, "positive": 0, "negative": 0, "neutral": 5},
    "articles": [
        {
            "title": "ETFs Bought $134.0 Million of Alphabet (GOOG) on Wednesday",
            "source": "GuruFocus.com",
            "date": "2026-11-27",
            "url": "https://www.gurufocus.com/news/googl-etf",
            "sentiment": "neutral",
        }
    ],
    "insights": ["No major corporate event keywords detected in recent headlines."],
    "limitations": ["Sentiment is keyword-based and approximate; read the linked sources before relying on it."],
}

MOCK_RISK = {
    "status": "success",
    "label": "high",
    "summary": "Overall risk assessed as high; 0 conflicting finding(s).",
    "metrics": {"volatility annual pct": 33.68, "max drawdown pct": -34.11},
    "conflicts": [],
    "insights": ["High annualised volatility (33.68%).", "Significant maximum drawdown (-34.11%)."],
    "limitations": ["Risk metrics are historical; scenarios are illustrative, not forecasts."],
}

CLEAN_ROW = {"date": "2026-11-25", "open": 265.1, "high": 273.62, "low": 262.73, "close": 273.1, "volume": 41280000}


def initial_state():
    return {
        "ticker": "GOOGL",
        "symbol": "GOOGL",
        "market": "US",
        "period": "1y",
        "source_meta": {
            "name": "Yahoo Finance",
            "url": "https://finance.yahoo.com/quote/GOOGL",
            "retrieved_at": "2026-12-09T10:00:00+00:00",
        },
        "clean_rows": [dict(CLEAN_ROW)],
        "fundamental": None,
        "technical": None,
        "news": None,
        "risk": None,
        "retry_counts": {"fundamental": 0, "technical": 0, "news": 0, "risk": 0},
        "errors": {},
        "conflicts": [],
        "source_documents": [],
        "execution_trace": [],
        "final_report": None,
    }


def patched_agents(news=MOCK_NEWS, fund=MOCK_FUND, tech=MOCK_TECH, risk=MOCK_RISK, **news_kwargs):
    """Patch all four agents. Pass side_effect=... through news_kwargs to simulate failures."""
    news_patch = (patch.object(graph_mod, "run_news_agent", **news_kwargs) if news_kwargs
                  else patch.object(graph_mod, "run_news_agent", return_value=news))
    return (
        patch.object(graph_mod, "run_fundamental_agent", return_value=fund),
        patch.object(graph_mod, "run_technical_agent", return_value=tech),
        news_patch,
        patch.object(graph_mod, "run_risk_agent", return_value=risk),
    )


def test_supervisor_orchestration_and_conflicts():
    p1, p2, p3, p4 = patched_agents()
    with p1, p2, p3, p4:
        out = graph_mod.build_research_graph().invoke(initial_state())
    rep = out["final_report"]
    assert rep["ticker"] == "GOOGL"
    assert rep["stance"] == "HOLD / ACCUMULATE"
    assert len(out["conflicts"]) == 2
    assert len(rep["factual_data"]["sources"]) == 2


def test_bounded_retries_and_unavailable_handling():
    p1, p2, p3, p4 = patched_agents(side_effect=RuntimeError("News API 503"))
    with p1, p2, p3 as mocked_news, p4:
        out = graph_mod.build_research_graph().invoke(initial_state())
    assert mocked_news.call_count == graph_mod.MAX_RETRIES
    assert out["news"]["status"] == "unavailable"
    assert out["news"]["articles"] == []                      # nothing invented
    assert any("News Agent remained unavailable" in c for c in out["conflicts"])
    assert out["final_report"] is not None                    # report is still produced


def test_flaky_news_agent_recovers_on_retry():
    p1, p2, p3, p4 = patched_agents(side_effect=[RuntimeError("503"), MOCK_NEWS])
    with p1, p2, p3 as mocked_news, p4:
        out = graph_mod.build_research_graph().invoke(initial_state())
    assert mocked_news.call_count == 2
    assert out["news"]["status"] == "success"
    assert not any("remained unavailable" in c for c in out["conflicts"])


def test_technical_failure_makes_risk_unavailable_not_invented():
    with patch.object(graph_mod, "run_fundamental_agent", return_value=MOCK_FUND), \
         patch.object(graph_mod, "run_technical_agent", side_effect=ValueError("not enough history")), \
         patch.object(graph_mod, "run_news_agent", return_value=MOCK_NEWS), \
         patch.object(graph_mod, "run_risk_agent", return_value=MOCK_RISK) as mocked_risk:
        out = graph_mod.build_research_graph().invoke(initial_state())
    assert out["technical"]["status"] == "unavailable"
    assert out["risk"]["status"] == "unavailable"
    mocked_risk.assert_not_called()                           # risk never runs on missing inputs
    assert out["final_report"]["ai_interpretation"]["agent_statuses"]["risk"] == "unavailable"


def _login(client):
    creds = {"email": "m3tester@example.com", "password": "Password123"}
    reg = client.post("/api/auth/register", json=creds)
    if reg.status_code == 409:
        reg = client.post("/api/auth/login", json=creds)
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


FAKE_LIVE = (
    [dict(CLEAN_ROW)],
    {"name": "Yahoo Finance (yfinance)", "live": True, "symbol": "GOOGL",
     "url": "https://finance.yahoo.com/quote/GOOGL", "retrieved_at": "2026-12-09T10:00:00+00:00"},
)


def test_end_to_end_api_and_db_persistence():
    client = TestClient(main_mod.app)
    headers = _login(client)
    before = {t["name"]: t["row_count"] for t in client.get("/api/db/schema", headers=headers).json()["tables"]}

    p1, p2, p3, p4 = patched_agents()
    with p1, p2, p3, p4, patch.object(main_mod, "fetch_market_data", return_value=FAKE_LIVE):
        res = client.post("/api/research", json={"ticker": "GOOGL", "market": "US", "period": "1y"}, headers=headers)

    assert res.status_code == 200
    body = res.json()
    assert body["research_report"]["stance"] == "HOLD / ACCUMULATE"

    after = {t["name"]: t["row_count"] for t in client.get("/api/db/schema", headers=headers).json()["tables"]}
    assert after["research_reports"] == before["research_reports"] + 1      # exactly one report per task
    assert after["agent_results"] == before["agent_results"] + 4            # exactly four agent rows per task


def test_sample_data_report_is_labelled_as_synthetic():
    client = TestClient(main_mod.app)
    headers = _login(client)
    fake_sample = (FAKE_LIVE[0], {**FAKE_LIVE[1], "live": False, "name": "Built-in sample generator", "url": "local://sample"})

    p1, p2, p3, p4 = patched_agents()
    with p1, p2, p3, p4, patch.object(main_mod, "fetch_market_data", return_value=fake_sample):
        res = client.post("/api/research", json={"ticker": "GOOGL", "market": "US", "period": "1y"}, headers=headers)

    assert res.status_code == 200
    assert res.json()["research_report"]["limitations"][0].startswith("SAMPLE (synthetic)")


def test_unauthenticated_password_reset_is_disabled():
    client = TestClient(main_mod.app)
    res = client.post("/api/auth/reset-password", json={"email": "m3tester@example.com", "password": "Hacked12345"})
    assert res.status_code == 403
    # original password must still work
    ok = client.post("/api/auth/login", json={"email": "m3tester@example.com", "password": "Password123"})
    assert ok.status_code == 200


def test_change_password_requires_login_and_works():
    client = TestClient(main_mod.app)
    assert client.post("/api/auth/change-password", json={"new_password": "NewPassword123"}).status_code == 401
    headers = _login(client)
    assert client.post("/api/auth/change-password", json={"new_password": "NewPassword123"}, headers=headers).status_code == 200
    # put it back so the other tests can log in
    client.post("/api/auth/change-password", json={"new_password": "Password123"}, headers=headers)