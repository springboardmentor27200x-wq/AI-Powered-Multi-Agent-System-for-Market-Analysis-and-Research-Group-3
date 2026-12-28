"""Tests for: (1) ratio calculations, (2) Pydantic agent schemas, (3) complete report content."""
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

import agents
import multi_agent_graph as graph_mod
import ratios
from schemas import FundamentalOutput, NewsOutput, RiskOutput, TechnicalOutput


# =============== 1. Ratio functions vs hand calculations ===============
def test_ratio_functions_match_hand_calculations():
    assert ratios.pe_ratio(100, 5) == 20.0                 # 100 / 5
    assert ratios.pb_ratio(6000, 1200) == 5.0              # 6000 / 1200
    assert ratios.roe_pct(480, 1200) == 40.0               # 480 / 1200 * 100
    assert ratios.net_margin_pct(480, 2400) == 20.0        # 480 / 2400 * 100
    assert ratios.debt_to_equity(120, 1200) == 0.1         # 120 / 1200
    assert ratios.current_ratio(900, 300) == 3.0           # 900 / 300
    assert ratios.growth_pct(2400, 2000) == 20.0           # (2400-2000)/2000 * 100


def test_ratio_functions_return_none_instead_of_guessing():
    assert ratios.pe_ratio(100, -2) is None                # negative EPS: P/E not meaningful
    assert ratios.pe_ratio(None, 5) is None
    assert ratios.roe_pct(100, 0) is None                  # zero equity
    assert ratios.roe_pct(100, -50) is None                # negative equity
    assert ratios.current_ratio(10, 0) is None
    assert ratios.growth_pct(10, 0) is None
    assert ratios.growth_pct(10, -5) is None
    assert ratios.net_margin_pct(float("nan"), 100) is None


# =============== Fundamental agent built from financial statements ===============
YEARS = [pd.Timestamp("2026-03-31"), pd.Timestamp("2025-03-31")]
INCOME = pd.DataFrame({YEARS[0]: {"Total Revenue": 2400.0, "Net Income": 480.0},
                       YEARS[1]: {"Total Revenue": 2000.0, "Net Income": 400.0}})
BALANCE = pd.DataFrame({YEARS[0]: {"Stockholders Equity": 1200.0, "Total Debt": 120.0, "Current Assets": 900.0, "Current Liabilities": 300.0},
                        YEARS[1]: {"Stockholders Equity": 1000.0, "Total Debt": 100.0, "Current Assets": 800.0, "Current Liabilities": 300.0}})


class FullTicker:
    def __init__(self, info, income=INCOME, balance=BALANCE):
        self.info, self.financials, self.balance_sheet, self.news = info, income, balance, []


INFO = {"currentPrice": 100.0, "trailingEps": 5.0, "marketCap": 6000.0, "currency": "INR", "financialCurrency": "INR",
        "trailingPE": 20.0, "priceToBook": 5.0, "returnOnEquity": 0.41, "profitMargins": 0.30,
        "debtToEquity": 10.0, "currentRatio": 3.0, "revenueGrowth": 0.1, "earningsGrowth": 0.1,
        "longName": "Test Co Ltd", "sector": "Technology", "industry": "IT Services", "exchange": "NSI"}


def test_fundamental_ratios_are_calculated_from_statements():
    with patch.object(agents.yf, "Ticker", return_value=FullTicker(INFO)):
        res = agents.run_fundamental_agent("TEST.NS")
    m = res["metrics"]
    assert m["net margin pct"] == 20.0 and m["roe pct"] == 40.0 and m["debt to equity"] == 0.1
    assert m["current ratio"] == 3.0 and m["pe ratio"] == 20.0 and m["pb ratio"] == 5.0
    assert m["revenue growth pct"] == 20.0 and m["net income growth pct"] == 20.0
    assert res["metric_sources"]["roe pct"] == "calculated"
    assert res["metric_sources"]["eps"] == "provider"            # EPS is taken from the provider
    assert res["profile"]["name"] == "Test Co Ltd" and res["profile"]["sector"] == "Technology"


def test_calculated_ratios_are_cross_checked_against_provider():
    with patch.object(agents.yf, "Ticker", return_value=FullTicker(INFO)):
        res = agents.run_fundamental_agent("TEST.NS")
    rec = {r["metric"]: r for r in res["reconciliation"]}
    assert rec["roe pct"]["agrees"] is True                      # 40.0 vs 41.0 -> 2.44% apart
    assert rec["roe pct"]["diff_pct"] == pytest.approx(2.44, abs=0.01)
    assert rec["net margin pct"]["agrees"] is False              # 20.0 vs 30.0 -> 33% apart
    assert any("net margin pct" in l and "differs" in l for l in res["limitations"])


def test_provider_values_are_used_when_statements_are_missing():
    with patch.object(agents.yf, "Ticker", return_value=FullTicker(INFO, income=None, balance=None)):
        res = agents.run_fundamental_agent("TEST.NS")
    assert res["metrics"]["roe pct"] == 41.0
    assert res["metric_sources"]["roe pct"] == "provider"
    assert all(r["metric"] == "pe ratio" for r in res["reconciliation"])   # only P/E (price/EPS) needs no statements
    assert not any(src == "calculated" for name, src in res["metric_sources"].items() if name not in ("eps", "pe ratio"))
    assert any("statements were unavailable" in l for l in res["limitations"])


def test_pe_pb_not_calculated_when_currencies_differ():
    info = {**INFO, "currency": "USD", "financialCurrency": "TWD"}
    with patch.object(agents.yf, "Ticker", return_value=FullTicker(info)):
        res = agents.run_fundamental_agent("TEST")
    assert res["metric_sources"]["pe ratio"] == "provider"       # would be wrong across currencies
    assert res["metric_sources"]["roe pct"] == "calculated"      # unit-free ratios are still fine


# =============== 2. Pydantic schemas ===============
def _good_fund():
    with patch.object(agents.yf, "Ticker", return_value=FullTicker(INFO)):
        return agents.run_fundamental_agent("TEST.NS")


def _prices(n=120):
    rng = np.random.default_rng(1)
    closes = 100 * np.cumprod(1 + rng.normal(0.001, 0.01, n))
    return pd.DataFrame({"Date": [f"d{i}" for i in range(n)], "Close": closes})


def test_real_agent_outputs_satisfy_their_schemas():
    FundamentalOutput.model_validate(_good_fund())
    tech = agents.run_technical_agent(_prices())
    TechnicalOutput.model_validate(tech)
    RiskOutput.model_validate(agents.run_risk_agent(tech, {"label": "neutral"}))
    feed = [{"content": {"title": "Test Co wins record deal", "canonicalUrl": {"url": "https://ex.com/a"},
                         "pubDate": "2026-11-01T00:00:00Z", "provider": {"displayName": "Wire"}}}]

    class T:
        news, info = feed, {"shortName": "TEST CO LTD"}

    with patch.object(agents.yf, "Ticker", return_value=T()):
        NewsOutput.model_validate(agents.run_news_agent("TEST.NS"))


def test_technical_chart_dates_are_always_strings():
    df = _prices()
    df["Date"] = pd.date_range("2026-01-01", periods=len(df))      # real Timestamps, not strings
    tech = agents.run_technical_agent(df)
    assert all(isinstance(d, str) for d in tech["charts"]["dates"])
    TechnicalOutput.model_validate(tech)


def test_schema_rejects_malformed_outputs():
    base = {"status": "success", "summary": "x", "insights": [], "limitations": []}
    with pytest.raises(ValidationError):                         # unknown label
        RiskOutput.model_validate({**base, "label": "scary", "metrics": {"volatility annual pct": 1, "max drawdown pct": -1}})
    with pytest.raises(ValidationError):                         # risk metrics must be numbers
        RiskOutput.model_validate({**base, "label": "low", "metrics": {"volatility annual pct": "N/A", "max drawdown pct": -1}})
    with pytest.raises(ValidationError):                         # technical needs volatility + drawdown
        TechnicalOutput.model_validate({**base, "label": "uptrend", "metrics": {"last close": 10}})
    with pytest.raises(ValidationError):                         # news link must be http(s)
        NewsOutput.model_validate({**base, "label": "neutral", "articles": [
            {"title": "t", "source": "s", "date": "d", "url": "javascript:alert(1)", "sentiment": "neutral"}]})
    with pytest.raises(ValidationError):                         # failed results are not valid "success" outputs
        FundamentalOutput.model_validate({**base, "status": "failed", "label": "strong", "metrics": {}})


def _initial_state():
    return {"ticker": "T", "symbol": "T", "market": "US", "period": "1y", "source_meta": {},
            "clean_rows": [{"date": "2026-11-25", "open": 1, "high": 2, "low": 1, "close": 2, "volume": 10}],
            "fundamental": None, "technical": None, "news": None, "risk": None,
            "retry_counts": {"fundamental": 0, "technical": 0, "news": 0, "risk": 0},
            "errors": {}, "conflicts": [], "source_documents": [], "execution_trace": [], "final_report": None}


GOOD_TECH = {"status": "success", "label": "uptrend", "summary": "s", "metrics": {"volatility annual pct": 20.0, "max drawdown pct": -5.0, "last close": 10.0}}
GOOD_RISK = {"status": "success", "label": "low", "summary": "s", "metrics": {"volatility annual pct": 20.0, "max drawdown pct": -5.0}}
GOOD_NEWS = {"status": "success", "label": "neutral", "summary": "s", "counts": {"articles": 0}, "articles": []}


def test_supervisor_marks_schema_violating_agent_as_unavailable():
    bad_news = {**GOOD_NEWS, "articles": [{"title": "t", "source": "s", "date": "d", "url": "javascript:x", "sentiment": "neutral"}]}
    with patch.object(graph_mod, "run_fundamental_agent", return_value=_good_fund()), \
         patch.object(graph_mod, "run_technical_agent", return_value=dict(GOOD_TECH)), \
         patch.object(graph_mod, "run_news_agent", return_value=bad_news) as news_mock, \
         patch.object(graph_mod, "run_risk_agent", return_value=dict(GOOD_RISK)):
        out = graph_mod.build_research_graph().invoke(_initial_state())
    assert news_mock.call_count == graph_mod.MAX_RETRIES          # retried, never accepted
    assert out["news"]["status"] == "unavailable"
    assert "schema validation" in out["errors"]["news"]


# =============== 3. Report completeness ===============
def test_final_report_contains_every_required_section():
    with patch.object(graph_mod, "run_fundamental_agent", return_value=_good_fund()), \
         patch.object(graph_mod, "run_technical_agent", return_value=dict(GOOD_TECH)), \
         patch.object(graph_mod, "run_news_agent", return_value=dict(GOOD_NEWS)), \
         patch.object(graph_mod, "run_risk_agent", return_value=dict(GOOD_RISK)):
        report = graph_mod.build_research_graph().invoke(_initial_state())["final_report"]
    assert report["company_overview"]["name"] == "Test Co Ltd"
    assert report["company_overview"]["market"] == "US"
    details = report["agent_details"]
    assert set(details) == {"fundamental", "technical", "news", "risk"}
    assert details["fundamental"]["metrics"]["roe pct"] == 40.0
    assert details["fundamental"]["reconciliation"]
    assert "charts" not in details["technical"]                   # keep the stored report small
    assert "articles" in details["news"] and "conflicts" in details["risk"]
    for section in ("factual_data", "calculated_metrics", "ai_interpretation", "limitations"):
        assert section in report