"""Agent behaviour: structured outputs, failure handling, conflict detection."""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from app.agents.fundamental import FINANCIAL_NOTE, FundamentalAnalysisAgent, data_quality_issues
from app.agents.news import NewsSentimentAgent, short_company_name
from app.agents.risk import RiskAnalysisAgent
from app.agents.schemas import AgentStatus, FinancialPeriod, FinancialSnapshot, NewsItem
from app.agents.technical import TechnicalAnalysisAgent
from app.services.news_provider import ProviderError
from app.services.sentiment import LexiconSentimentClassifier, tag_events
from tests.helpers import make_ohlcv, make_prices

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)


def trending(n=300, up=True):
    base = np.linspace(100, 200, n) if up else np.linspace(200, 100, n)
    noise = np.random.default_rng(1).normal(0, 0.5, n)
    s = pd.Series(base + noise, index=pd.bdate_range(end="2026-12-02", periods=n))
    return make_ohlcv(s)


def snapshot(**cur_over):
    cur = dict(fiscal_year=2025, revenue=1200.0, operating_income=180.0, net_income=120.0,
               total_assets=2000.0, total_debt=500.0, total_equity=1000.0, current_assets=600.0,
               current_liabilities=400.0, interest_expense=30.0, eps=1.2, shares_outstanding=100.0)
    cur.update(cur_over)
    prev = dict(fiscal_year=2024, revenue=1000.0, operating_income=150.0, net_income=100.0,
                total_assets=1800.0, total_debt=450.0, total_equity=900.0, current_assets=550.0,
                current_liabilities=400.0, interest_expense=28.0, eps=1.0, shares_outstanding=100.0)
    return FinancialSnapshot(ticker="TEST", periods=[FinancialPeriod(**prev), FinancialPeriod(**cur)], price=36.0)


# ---- technical -------------------------------------------------------------
def test_technical_uptrend_and_downtrend():
    up = TechnicalAnalysisAgent().run("UP", trending(up=True))
    assert up.status == AgentStatus.SUCCESS and up.artifacts["trend"] == "upward"
    assert up.metrics["rsi_14"].value > 60
    down = TechnicalAnalysisAgent().run("DN", trending(up=False))
    assert down.artifacts["trend"] == "downward"
    cd = up.artifacts["chart_data"]
    assert len(cd["dates"]) == len(cd["close"]) == len(cd["rsi_14"]) == 250


def test_technical_accepts_m1_capitalised_columns_and_tz_aware_index():
    df = trending().rename(columns=str.title)            # Open/High/Low/Close/Volume as in Milestone 1
    df.index = df.index.tz_localize("Asia/Kolkata")
    out = TechnicalAnalysisAgent().run("TZ", df)
    assert out.status == AgentStatus.SUCCESS


def test_technical_short_history_fails_cleanly_and_missing_columns_are_caught():
    short = TechnicalAnalysisAgent().run("S", make_ohlcv(make_prices(n=20)))
    assert short.status == AgentStatus.FAILED and "35" in short.error
    bad = TechnicalAnalysisAgent().run("B", pd.DataFrame({"close": [1, 2, 3]}))
    assert bad.status == AgentStatus.FAILED and "Missing OHLCV" in bad.error


def test_technical_partial_without_200_rows_and_dedup():
    df = make_ohlcv(make_prices(n=120))
    df = pd.concat([df, df.iloc[[-1]]])
    out = TechnicalAnalysisAgent().run("P", df)
    assert out.status == AgentStatus.PARTIAL
    assert out.metrics["sma_200"].value is None
    assert any("duplicate" in l for l in out.limitations)
    assert any("not guaranteed predictions" in l for l in out.limitations)


# ---- fundamental -----------------------------------------------------------
def test_fundamental_metrics_match_hand_calculation():
    out = FundamentalAnalysisAgent().run(snapshot())
    m = {k: v.value for k, v in out.metrics.items()}
    assert abs(m["revenue_growth_yoy"] - 0.20) < 1e-12
    assert abs(m["net_margin"] - 0.10) < 1e-12
    assert abs(m["roe"] - 120 / 950) < 1e-12            # average equity (900+1000)/2
    assert abs(m["pe"] - 30.0) < 1e-12                  # 36 / 1.2
    assert abs(m["pb"] - 3.6) < 1e-12                   # 36 / (1000/100)
    assert abs(m["debt_to_equity"] - 0.5) < 1e-12
    assert abs(m["interest_coverage"] - 6.0) < 1e-12


def test_fundamental_negative_eps_and_missing_data_are_not_imputed():
    out = FundamentalAnalysisAgent().run(snapshot(eps=-0.5, net_income=-50.0, total_equity=None))
    assert out.metrics["pe"].value is None and "not meaningful" in out.metrics["pe"].note
    assert out.metrics["roe"].value is None
    assert out.status == AgentStatus.PARTIAL
    assert any("missing" in l.lower() for l in out.limitations)
    assert any(f.severity == "high" for f in out.findings)       # loss-making flagged


def test_fundamental_no_data_is_unavailable():
    out = FundamentalAnalysisAgent().run(FinancialSnapshot(ticker="X"))
    assert out.status == AgentStatus.UNAVAILABLE and out.metrics == {}


def test_fundamental_refuses_to_mix_price_and_statement_currencies():
    snap = snapshot()
    snap.currency, snap.price_currency = "INR", "USD"
    out = FundamentalAnalysisAgent().run(snap)
    assert out.metrics["pe"].value is None and out.metrics["pb"].value is None
    assert any("mixing currencies" in l for l in out.limitations)
    snap.price_currency = "INR"
    assert FundamentalAnalysisAgent().run(snap).metrics["pe"].value == 30.0


def test_fundamental_quality_checks_and_peers():
    issues = data_quality_issues([FinancialPeriod(fiscal_year=2025, total_debt=300.0, total_assets=100.0)])
    assert any("exceeds total assets" in i for i in issues)
    peers = [snapshot(), snapshot(net_income=60.0, eps=0.6), snapshot(net_income=90.0, eps=0.9)]
    out = FundamentalAnalysisAgent().run(snapshot(), peers=peers)
    assert out.metrics["peer_median_net_margin"].value is not None


# ---- news ------------------------------------------------------------------
class FakeProvider:
    def __init__(self, items=None, fail_times=0):
        self.items, self.fail_times, self.calls = items or [], fail_times, 0

    def fetch(self, query, since, limit):
        self.calls += 1
        if self.calls <= self.fail_times:
            raise ProviderError("boom")
        return self.items


def item(title, url, days_ago=1, desc=""):
    return NewsItem(title=title, url=url, description=desc, published_at=NOW - timedelta(days=days_ago))


def test_news_failure_after_retries_is_unavailable_and_invents_nothing():
    prov = FakeProvider(fail_times=99)
    agent = NewsSentimentAgent(prov, max_retries=2, sleep=lambda s: None)
    out = agent.run("TEST", "Testco", now=NOW)
    assert prov.calls == 3
    assert out.status == AgentStatus.UNAVAILABLE and out.sources == [] and out.artifacts == {}


def test_news_recovers_on_retry_and_cleans_items():
    items = [item("Testco beats profit estimates", "http://a/1"),
             item("Testco beats profit estimates", "http://a/2"),          # duplicate title
             item("Testco faces fraud probe and lawsuit", "http://a/3", desc="fine and penalty risk"),
             item("Unrelated company soars", "http://a/4"),                # off-topic
             item("Testco old news", "http://a/5", days_ago=90)]           # outside window
    prov = FakeProvider(items, fail_times=1)
    out = NewsSentimentAgent(prov, sleep=lambda s: None).run("TEST", "Testco", days=14, now=NOW)
    assert out.status == AgentStatus.SUCCESS and prov.calls == 2
    assert out.metrics["article_count"].value == 2
    assert all(s.url and s.published_at for s in out.sources)
    sentiments = {r["title"]: r["sentiment"] for r in out.artifacts["items"]}
    assert sentiments["Testco beats profit estimates"] == "positive"
    assert sentiments["Testco faces fraud probe and lawsuit"] == "negative"
    assert any("conflicting" in f.statement.lower() for f in out.findings)


def test_news_relevance_uses_word_boundaries_and_normalised_company_names():
    assert short_company_name("Reliance Industries Limited") == "Reliance Industries"
    assert short_company_name("Apple Inc.") == "Apple"
    assert short_company_name(None) is None
    items = [item("Reliance Industries posts record profit", "http://a/1"),     # matches short name
             item("Why you should switch your mobile plan", "http://a/2"),      # 'itc' inside 'switch'
             item("ITC shares jump on dividend", "http://a/3")]
    out = NewsSentimentAgent(FakeProvider(items), sleep=lambda s: None).run(
        "ITC.NS", "ITC Limited", now=NOW)
    titles = [r["title"] for r in out.artifacts["items"]]
    assert titles == ["ITC shares jump on dividend"]
    out2 = NewsSentimentAgent(FakeProvider(items), sleep=lambda s: None).run(
        "RELIANCE.NS", "Reliance Industries Limited", now=NOW)
    assert [r["title"] for r in out2.artifacts["items"]] == ["Reliance Industries posts record profit"]


def test_news_empty_result_is_partial_not_fabricated():
    out = NewsSentimentAgent(FakeProvider([]), sleep=lambda s: None).run("TEST", "Testco", now=NOW)
    assert out.status == AgentStatus.PARTIAL and out.metrics["article_count"].value == 0


def test_sentiment_lexicon_negation():
    c = LexiconSentimentClassifier()
    assert c.classify("Profit growth beats estimates")[0] == "positive"
    assert c.classify("Shares plunge on weak results")[0] == "negative"
    assert c.classify("Company did not beat estimates")[0] == "negative"
    assert c.classify("Company holds annual meeting")[0] == "neutral"


# ---- risk ------------------------------------------------------------------
def test_risk_metrics_and_conflict_between_technical_and_fundamental():
    df = trending(up=True)
    tech = TechnicalAnalysisAgent().run("T", df)
    fund = FundamentalAnalysisAgent().run(snapshot(net_income=60.0, eps=0.6))   # profit down 40%
    out = RiskAnalysisAgent().run("T", df, fund, tech, None, now=NOW)
    assert out.metrics["max_drawdown"].value <= 0
    assert out.metrics["hist_vol_annualized"].value > 0
    assert len(out.artifacts["scenarios"]) == 4
    assert any("upward" in c and "profitab" in c for c in out.artifacts["conflicts"])
    assert any("news analysis (not run)" in m for m in out.artifacts["missing_or_outdated"])
    assert out.status == AgentStatus.PARTIAL        # news missing


def test_risk_flags_failed_agents_and_stale_data():
    df = make_ohlcv(make_prices(n=100))                    # ends in 2023: stale vs NOW
    news_failed = NewsSentimentAgent(FakeProvider(fail_times=99), max_retries=0, sleep=lambda s: None).run("T", "Testco", now=NOW)
    out = RiskAnalysisAgent().run("T", df, None, None, news_failed, now=NOW)
    miss = " | ".join(out.artifacts["missing_or_outdated"])
    assert "price data" in miss and "news analysis (unavailable" in miss


def test_risk_handles_no_prices_and_tz_aware_prices():
    out = RiskAnalysisAgent().run("T", None, now=NOW)
    assert out.status == AgentStatus.PARTIAL and "max_drawdown" not in out.metrics
    df = trending()
    df.index = df.index.tz_localize("Asia/Kolkata")
    assert "max_drawdown" in RiskAnalysisAgent().run("T", df, now=NOW).metrics


def test_outputs_are_json_serialisable():
    out = TechnicalAnalysisAgent().run("T", trending())
    json.dumps(out.model_dump(mode="json"))


def test_event_tags_use_whole_words():
    assert tag_events("Retail favourites: HDFC Bank among top 10 stocks") == []                 # 'ban' inside 'Bank'
    assert tag_events("Day trading guide: intraday steps for Bank Nifty") == []                 # 'eps' in 'steps'
    assert tag_events("Promoter holdings fell in Q2") == []                                     # a quarter is not earnings
    assert "regulatory" in tag_events("SEBI opens probe into the company")
    assert "regulatory" in tag_events("Regulator bans the product")
    assert "earnings" in tag_events("Q2 results beat estimates, net profit up")
    assert "acquisition" in tag_events("Jio announces acquisition of a stake in a startup")
    assert tag_events("Company holds annual meeting") == []


def test_fundamental_ignores_fiscal_years_with_no_data_and_computes_cagr():
    def year(fy, rev, ni):
        return FinancialPeriod(fiscal_year=fy, revenue=rev, net_income=ni, total_equity=1000.0, total_debt=300.0,
                               operating_income=rev * 0.15 if rev else None, eps=ni / 100 if ni else None, shares_outstanding=100.0)
    snap = FinancialSnapshot(ticker="T", price=50.0, periods=[
        FinancialPeriod(fiscal_year=2022), year(2023, 1000.0, 90.0), year(2024, 1100.0, 100.0), year(2025, 1210.0, 121.0)])
    out = FundamentalAnalysisAgent().run(snap)
    assert [h["fiscal_year"] for h in out.artifacts["history"]] == [2023, 2024, 2025]
    assert abs(out.metrics["revenue_cagr"].value - 0.10) < 1e-9                  # (1210/1000)^(1/2) - 1
    assert any("FY2022" in l and "ignored" in l for l in out.limitations)
    all_empty = FundamentalAnalysisAgent().run(FinancialSnapshot(ticker="T", periods=[FinancialPeriod(fiscal_year=2025)]))
    assert all_empty.status == AgentStatus.UNAVAILABLE


def test_a_bank_is_judged_on_the_ratios_that_apply_to_it():
    no_industrial_lines = dict(operating_income=None, current_assets=None, current_liabilities=None)
    bank = snapshot(**no_industrial_lines)
    bank.periods[0].operating_income = bank.periods[0].current_assets = bank.periods[0].current_liabilities = None
    bank.sector = "Financial Services"
    out = FundamentalAnalysisAgent().run(bank)
    assert out.status == AgentStatus.SUCCESS                                            # nothing was actually missing
    assert not any("is missing" in l for l in out.limitations)
    for key in ("current_ratio", "interest_coverage", "debt_to_equity", "operating_margin"):
        assert out.metrics[key].value is None and out.metrics[key].note == FINANCIAL_NOTE, key
    assert out.metrics["net_margin"].value is not None and out.metrics["roe"].value is not None and out.metrics["pe"].value is not None
    assert any("financial company" in l and "net interest margin" in l for l in out.limitations)
    assert out.artifacts["financial_company"] is True
    assert not any(f.evidence and f.evidence[0] in ("debt_to_equity", "interest_coverage", "current_ratio") for f in out.findings)

    # the same gaps in a non-financial company are still reported as missing data
    plain = snapshot(**no_industrial_lines)
    plain.periods[0].operating_income = plain.periods[0].current_assets = plain.periods[0].current_liabilities = None
    out2 = FundamentalAnalysisAgent().run(plain)
    assert out2.status == AgentStatus.PARTIAL and any("is missing" in l for l in out2.limitations)
    assert out2.artifacts["financial_company"] is False


def test_bank_leverage_is_not_flagged_as_a_risk():
    bank = snapshot(total_debt=5000.0)                         # D/E would be 5x for an industrial company
    bank.sector = "Financial Services"
    fund = FundamentalAnalysisAgent().run(bank)
    risk = RiskAnalysisAgent().run("B", trending(), fund, None, None, now=NOW)
    assert not any("leverage" in f.statement.lower() for f in risk.findings)
    plain = FundamentalAnalysisAgent().run(snapshot(total_debt=5000.0))
    assert any("leverage" in f.statement.lower() for f in RiskAnalysisAgent().run("B", trending(), plain, None, None, now=NOW).findings)
