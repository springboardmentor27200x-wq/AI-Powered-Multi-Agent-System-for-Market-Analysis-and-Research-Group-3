"""AnalysisService: context building, agent runs, persistence, graceful degradation.
Uses mongomock and offline fakes; nothing touches the network."""
import json
import math

import mongomock

from app.agents.schemas import AgentStatus
from app.models import AGENT_RESULTS, RESEARCH_TASKS, SOURCE_DOCUMENTS, utcnow
from app.services.analysis import AGENT_NAMES, AnalysisService, jsonable
from app.services.market_data import MarketDataService
from tests.fakes import AnalysisFakeProvider, FakeNewsProvider


def make_service(news="default", **kw):
    db = mongomock.MongoClient(tz_aware=True)["svc_test"]
    market = MarketDataService(AnalysisFakeProvider(), cache_ttl=60)
    provider = FakeNewsProvider() if news == "default" else news
    return AnalysisService(db, market, provider, max_retries=0, **kw), db


def make_task(db, ticker="BIG.NS", market="NSE", period="1y", task_id="task1"):
    task = {"_id": task_id, "user_id": "u1", "ticker": ticker, "market": market,
            "requested_period": period, "status": "data_collected",
            "created_at": utcnow(), "completed_at": None}
    db[RESEARCH_TASKS].insert_one(task)
    return task


def test_run_all_returns_four_agents_and_persists_them():
    svc, db = make_service()
    task = make_task(db)
    results = svc.run_all(task)
    assert tuple(results) == AGENT_NAMES
    assert results["technical"].status == AgentStatus.SUCCESS
    assert results["fundamental"].status == AgentStatus.SUCCESS
    assert results["news"].status == AgentStatus.SUCCESS
    assert results["risk"].status == AgentStatus.SUCCESS
    assert results["fundamental"].metrics["pe"].value is not None        # price came from M1 history

    stored = {d["agent_name"]: d for d in db[AGENT_RESULTS].find({"task_id": "task1"})}
    assert set(stored) == set(AGENT_NAMES)
    assert all(d["output_json"]["ticker"] == "BIG.NS" for d in stored.values())
    json.dumps(stored["technical"]["output_json"])                         # JSON-safe
    assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["status"] == "analyzed"


def test_sources_are_stored_with_links_and_dates():
    svc, db = make_service()
    svc.run_all(make_task(db))
    docs = list(db[SOURCE_DOCUMENTS].find({"task_id": "task1"}))
    news = [d for d in docs if d["source_type"] == "news"]
    assert len(news) == 3 and all(d["source_url"] and d["published_at"] and d["content_hash"] for d in news)
    assert any(d["source_type"] == "financial_statement" for d in docs)


def test_rerun_replaces_instead_of_duplicating():
    svc, db = make_service()
    task = make_task(db)
    svc.run_all(task)
    svc.run_all(task)
    assert db[AGENT_RESULTS].count_documents({"task_id": "task1"}) == 4
    assert db[SOURCE_DOCUMENTS].count_documents({"task_id": "task1", "source_type": "news"}) == 3


def test_missing_news_provider_is_unavailable_not_an_error():
    svc, db = make_service(news=None)
    results = svc.run_all(make_task(db))
    assert results["news"].status == AgentStatus.UNAVAILABLE and results["news"].sources == []
    assert "NEWS_API_KEY" in results["news"].error
    assert results["technical"].status == AgentStatus.SUCCESS
    miss = " ".join(results["risk"].artifacts["missing_or_outdated"])
    assert "news analysis (unavailable" in miss and results["risk"].status == AgentStatus.PARTIAL


def test_failing_news_provider_invents_nothing():
    svc, db = make_service(news=FakeNewsProvider(fail=True))
    out = svc.run_agent(make_task(db), "news")
    assert out.status == AgentStatus.UNAVAILABLE and out.artifacts == {}
    assert db[SOURCE_DOCUMENTS].count_documents({"task_id": "task1"}) == 0


def test_missing_financials_only_degrades_the_fundamental_agent():
    svc, db = make_service()
    results = svc.run_all(make_task(db, ticker="NOFIN.NS"))
    assert results["fundamental"].status == AgentStatus.UNAVAILABLE
    assert results["technical"].status == AgentStatus.SUCCESS
    assert "fundamental analysis (unavailable" in " ".join(results["risk"].artifacts["missing_or_outdated"])


def test_unknown_symbol_degrades_everything_without_raising():
    svc, db = make_service()
    results = svc.run_all(make_task(db, ticker="NOPE.NS"))
    assert results["technical"].status == AgentStatus.UNAVAILABLE
    assert results["fundamental"].status == AgentStatus.UNAVAILABLE
    assert results["risk"].status == AgentStatus.PARTIAL and "max_drawdown" not in results["risk"].metrics
    assert db[AGENT_RESULTS].count_documents({"task_id": "task1"}) == 4


def test_short_requested_period_still_gets_indicators_and_says_so():
    svc, db = make_service()
    out = svc.run_agent(make_task(db, period="1mo"), "technical")
    assert out.status == AgentStatus.SUCCESS and out.metrics["sma_200"].value is not None
    assert any("You asked for 1mo" in l for l in out.limitations)


def test_insufficient_history_fails_the_technical_agent_cleanly():
    svc, db = make_service()
    out = svc.run_agent(make_task(db, ticker="TINY.NS"), "technical")
    assert out.status == AgentStatus.FAILED and "35" in out.error


def test_single_risk_run_reuses_stored_results():
    svc, db = make_service()
    task = make_task(db)
    full = svc.run_all(task)
    again = svc.run_agent(task, "risk")
    assert again.artifacts["conflicts"] == full["risk"].artifacts["conflicts"]
    assert again.status == full["risk"].status == AgentStatus.SUCCESS      # news/fundamental were found


def test_single_risk_run_with_nothing_stored_reports_gaps():
    svc, db = make_service()
    out = svc.run_agent(make_task(db), "risk")
    miss = " ".join(out.artifacts["missing_or_outdated"])
    assert "fundamental analysis (not run)" in miss and out.status == AgentStatus.PARTIAL


def test_currency_mismatch_blocks_valuation_ratios():
    svc, db = make_service()
    out = svc.run_agent(make_task(db, ticker="USD.NS"), "fundamental")
    assert out.metrics["pe"].value is None
    assert any("mixing currencies" in l for l in out.limitations)


def test_peers_are_used_and_failures_are_reported():
    svc, db = make_service()
    out = svc.run_agent(make_task(db), "fundamental", peers=("PEER1", "PEER2", "NOFIN"))
    assert out.metrics["peer_median_net_margin"].value is not None
    assert any("Peers skipped" in l and "NOFIN" in l for l in out.limitations)


def test_jsonable_removes_nan_and_inf():
    cleaned = jsonable({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": 2.5}})
    assert cleaned == {"a": None, "b": [1.0, None], "c": {"d": 2.5}}
    assert not any(isinstance(v, float) and not math.isfinite(v) for v in cleaned["b"] if v is not None)


def test_running_agents_one_at_a_time_marks_the_task_analyzed_after_the_fourth():
    svc, db = make_service()
    task = make_task(db)
    for name in ("technical", "fundamental", "news"):
        svc.run_agent(task, name)
        assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["status"] == "data_collected"
    svc.run_agent(task, "risk")
    assert db[RESEARCH_TASKS].find_one({"_id": "task1"})["status"] == "analyzed"


def test_sector_from_the_provider_reaches_the_fundamental_agent():
    svc, db = make_service()
    bank = svc.run_agent(make_task(db, ticker="BANK.NS"), "fundamental")
    assert bank.status == AgentStatus.SUCCESS and bank.artifacts["financial_company"] is True and bank.artifacts["sector"] == "Financial Services"
    svc2, db2 = make_service()
    energy = svc2.run_agent(make_task(db2, ticker="BIG.NS"), "fundamental")
    assert energy.artifacts["financial_company"] is False and energy.metrics["current_ratio"].value is not None
