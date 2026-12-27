from app.agents.graph import RESEARCH_GRAPH, supervisor_node
from app.services.market_data import normalize_ticker

def test_normalize_ticker():
    assert normalize_ticker("tcs", "NSE") == "TCS.NS"
    assert normalize_ticker("infy", "BSE") == "INFY.BO"
    assert normalize_ticker("aapl", "US") == "AAPL"

def test_supervisor_detects_conflict():
    state = {"technical_out": {"signal": "bullish"}, "fundamental_out": {"notes": ["high leverage"]}, "news_out": {"counts": {"positive": 1, "negative": 1, "neutral": 2}}}
    assert len(supervisor_node(state)["conflicts"]) == 1

def test_graph_runs_without_api_key(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "gemini_api_key", "")
    bundle = {"symbol": "TEST", "company_name": "Test Corp", "retrieved_at": "2026-12-27T00:00:00Z", "technical": {"latest_close": 110.0, "sma_20": 100.0, "rsi_14": 55.0}, "fundamental": {"profit_margin_pct": 15.0, "pe_ratio": 20.0, "debt_to_equity": 50.0}, "news": [], "risk": {"annualized_volatility_pct": 22.0}}
    out = RESEARCH_GRAPH.invoke({"bundle": bundle, "technical_out": {}, "fundamental_out": {}, "news_out": {}, "risk_out": {}, "conflicts": [], "retries": 0, "report_markdown": "", "summary": "", "limitations": ""})
    assert "Test Corp" in out["report_markdown"]
    assert "NOT guaranteed investment advice" in out["limitations"]
