"""Numerical validation of agent calculations against independent reference values."""
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

import agents


def _df(closes):
    return pd.DataFrame({"Date": [f"d{i}" for i in range(len(closes))], "Close": closes})


# ---------- Technical indicators ----------
def test_sma20_matches_manual_mean():
    result = agents.run_technical_agent(_df(list(range(1, 61))))
    assert result["metrics"]["sma 20"] == 50.5            # mean(41..60)


def test_rsi_matches_stockcharts_reference():
    """Published Wilder-RSI example (StockCharts 'RSI' worksheet): first values 70.53, 66.32, 66.55, 69.41."""
    closes = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4766, 45.8434,
              46.0826, 45.8951, 46.0328, 45.6141, 46.2820, 46.2820, 46.0028, 46.0328, 46.4116,
              46.2222, 45.6439]
    rsi = agents.rsi_wilder(pd.Series(closes), 14).dropna().round(2).tolist()
    for got, expected in zip(rsi, [70.53, 66.32, 66.55, 69.41]):
        assert got == pytest.approx(expected, abs=0.05)


def test_ema12_matches_pandas_recursive_formula():
    closes = [10, 11, 12, 11, 13, 14, 13, 15, 16, 15, 17, 18, 17, 19, 20]
    alpha, ema = 2 / 13, closes[0]
    for c in closes[1:]:
        ema = alpha * c + (1 - alpha) * ema
    assert agents.run_technical_agent(_df(closes))["metrics"]["ema 12"] == pytest.approx(round(ema, 2), abs=0.01)


def test_downtrend_is_reachable():
    falling = list(np.linspace(300, 100, 260))
    result = agents.run_technical_agent(_df(falling))
    assert result["label"] == "downtrend"
    assert result["score"] < 0


def test_uptrend_is_reachable():
    rising = list(np.linspace(100, 300, 260))
    assert agents.run_technical_agent(_df(rising))["label"] == "uptrend"


def test_max_drawdown_and_volatility_reference():
    closes = [100, 110, 99, 105, 90, 95]
    r = pd.Series(closes).pct_change().dropna()
    cum = (1 + r).cumprod()
    expected_dd = round(float(((cum - cum.cummax()) / cum.cummax()).min() * 100), 2)
    expected_vol = round(float(r.std() * np.sqrt(252) * 100), 2)
    m = agents.run_technical_agent(_df(closes))["metrics"]
    assert m["max drawdown pct"] == expected_dd
    assert m["volatility annual pct"] == expected_vol


def test_technical_agent_raises_on_too_little_data():
    with pytest.raises(ValueError):
        agents.run_technical_agent(_df([100.0, 101.0]))


# ---------- Risk ----------
def _tech(vol, dd, label="uptrend"):
    return {"label": label, "metrics": {"volatility annual pct": vol, "max drawdown pct": dd, "last close": 100.0}}


def test_risk_label_uses_drawdown_not_only_volatility():
    news = {"label": "neutral"}
    assert agents.run_risk_agent(_tech(33.0, -9.7), news)["label"] == "moderate"     # the TCS case from the demo
    assert agents.run_risk_agent(_tech(20.0, -30.0), news)["label"] == "high"        # deep drawdown alone
    assert agents.run_risk_agent(_tech(15.0, -5.0), news)["label"] == "low"
    assert agents.run_risk_agent(_tech(45.0, -5.0), news)["label"] == "high"


def test_risk_insights_are_consistent_with_numbers():
    ins = agents.run_risk_agent(_tech(33.0, -9.7), {"label": "neutral"})["insights"]
    assert ins[0].startswith("Moderate annualised volatility")
    assert ins[1].startswith("Shallow maximum drawdown")


# ---------- News ----------
class FakeTicker:
    def __init__(self, news, info):
        self.news, self.info = news, info


def _item(title, url="https://example.com/a", date="2026-11-24T10:00:00Z"):
    return {"content": {"title": title, "canonicalUrl": {"url": url}, "pubDate": date, "provider": {"displayName": "Wire"}}}


def test_news_filters_out_other_companies():
    feed = [
        _item("Can Best Buy (BBY) Stay Reasonable On Future Cash Flow?"),
        _item("TCS wins record $1 billion deal", "https://example.com/tcs"),
    ]
    info = {"shortName": "TATA CONSULTANCY SERV LTD"}
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker(feed, info)):
        res = agents.run_news_agent("TCS.NS")
    titles = [a["title"] for a in res["articles"]]
    assert titles == ["TCS wins record $1 billion deal"]
    assert res["articles"][0]["sentiment"] == "positive"


def test_news_sentiment_uses_whole_words_only():
    # "group", "support" and "startup" contain the letters 'up' but are NOT positive words
    feed = [_item("Infosys group shows support for startup ecosystem")]
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker(feed, {"shortName": "INFOSYS LIMITED"})):
        res = agents.run_news_agent("INFY.NS")
    assert res["articles"][0]["sentiment"] == "neutral"


def test_news_never_invents_links_or_titles():
    feed = [{"content": {"title": "Infosys beats estimates"}}]        # no URL at all
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker(feed, {"shortName": "INFOSYS LIMITED"})):
        res = agents.run_news_agent("INFY.NS")
    assert res["articles"] == []
    assert any("ignored" in l for l in res["limitations"])


def test_news_empty_feed_raises_so_supervisor_can_retry():
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker([], {})):
        with pytest.raises(RuntimeError):
            agents.run_news_agent("TCS.NS")


# ---------- Fundamental ----------
def test_fundamental_empty_info_raises():
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker([], {})):
        with pytest.raises(RuntimeError):
            agents.run_fundamental_agent("TCS.NS")


def test_fundamental_ratios_and_score():
    info = {"trailingEps": 142.79, "trailingPE": 18.86, "priceToBook": 8.19, "returnOnEquity": 0.4557,
            "profitMargins": 0.1822, "debtToEquity": 10.0, "currentRatio": 2.48,
            "revenueGrowth": 0.112, "earningsGrowth": 0.15}
    with patch.object(agents.yf, "Ticker", return_value=FakeTicker([], info)):
        res = agents.run_fundamental_agent("TCS.NS")
    assert res["metrics"]["roe pct"] == 45.57
    assert res["metrics"]["debt to equity"] == 0.1       # Yahoo gives percent (10.0) -> ratio 0.1
    assert res["score"] == 3 and res["label"] == "strong"