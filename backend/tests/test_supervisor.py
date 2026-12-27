"""Unit and integration tests for LangGraph Supervisor, Report Agent, and DB Persistence."""

from unittest.mock import MagicMock, patch
import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from app.agents.fundamental_agent import FundamentalAgentOutput
from app.agents.news_agent import NewsAgentOutput
from app.agents.report_agent import run_report_generation_agent
from app.agents.risk_agent import RiskAgentOutput
from app.agents.supervisor import execute_research_workflow
from app.agents.technical_agent import TechnicalAgentOutput
from app.db.persistence import _map_agent_status, _normalize_timestamp, save_research_run
from app.main import app
from app.routers.auth import _decode_supabase_jwt, optional_jwt, verify_jwt

client = TestClient(app)


def _make_mock_ticker():
    dates = pd.date_range("2026-01-01", periods=100, freq="B")
    close = np.linspace(1400.0, 1650.0, 100)
    mock_df = pd.DataFrame(
        {
            "Open": close - 5.0,
            "High": close + 10.0,
            "Low": close - 10.0,
            "Close": close,
            "Volume": np.full(100, 1500000),
        },
        index=dates,
    )
    mock_ticker = MagicMock()
    mock_ticker.history.return_value = mock_df
    mock_ticker.info = {
        "shortName": "Infosys Limited",
        "sector": "Information Technology",
        "currentPrice": 1650.0,
        "trailingEps": 62.5,
        "bookValue": 250.0,
        "marketCap": 6800000000000,
        "returnOnEquity": 0.29,
        "profitMargins": 0.17,
        "operatingMargins": 0.21,
        "debtToEquity": 9.5,
        "currentRatio": 2.3,
        "revenueGrowth": 0.08,
        "earningsGrowth": 0.11,
    }
    mock_ticker.income_stmt = pd.DataFrame()
    mock_ticker.balance_sheet = pd.DataFrame()
    mock_ticker.news = []
    return mock_ticker


def test_supervisor_workflow_end_to_end_with_mock_yfinance():
    mock_ticker = _make_mock_ticker()
    sample_news = [
        {
            "title": "Infosys wins cloud modernization deal",
            "source_url": "https://example.com/infy-deal",
            "publisher": "Economic Times",
            "published_at": "2026-05-01T10:00:00Z",
            "source_type": "google_rss",
        }
    ]
    with (
        patch("app.agents.supervisor.yf.Ticker", return_value=mock_ticker),
        patch("app.services.fundamental_analysis.yf.Ticker", return_value=mock_ticker),
        patch("app.agents.supervisor.fetch_stock_news", return_value=sample_news),
        patch("app.agents.llm_client.settings.gemini_api_key", ""),
        patch("app.agents.supervisor.settings.gemini_api_key", ""),
    ):
        state = execute_research_workflow("INFY", period="3mo")

    assert state["resolved"]["yfinance_symbol"] == "INFY.NS"
    assert set(state["agent_outputs"].keys()) == {"fundamental", "technical", "news", "risk"}
    assert state["report"]["recommendation"] in {"BUY", "HOLD", "SELL", "NEUTRAL"}
    assert "Advisory Verdict" in state["report"]["report_markdown"]
    assert "Factual Baseline vs. AI Interpretation" in state["report"]["report_markdown"]
    assert "Supporting Sources" in state["report"]["report_markdown"]
    assert len(state["source_documents"]) == 3
    nodes_run = [entry["node"] for entry in state["execution_log"]]
    assert nodes_run[0] == "supervisor_plan"
    assert "collect_market_data" in nodes_run
    assert "run_specialized_agents" in nodes_run
    assert nodes_run[-1] == "generate_report"


def test_supervisor_bounded_retry_on_transient_agent_failure():
    mock_ticker = _make_mock_ticker()

    fail_fund = FundamentalAgentOutput(
        status="failed",
        summary="",
        valuation_assessment="fair",
        financial_health="moderate",
        report_markdown="",
        execution_time_ms=10,
    )
    ok_fund = FundamentalAgentOutput(
        status="success",
        summary="Healthy margins.",
        valuation_assessment="fair",
        financial_health="strong",
        report_markdown="### Valuation\n- Fairly valued at 26.4x.",
        execution_time_ms=25,
    )
    ok_tech = TechnicalAgentOutput(
        status="success",
        summary="Upward trend.",
        trend_direction="upward",
        momentum_signal="bullish",
        report_markdown="### Trend\n- Above SMA-20.",
        execution_time_ms=20,
    )
    ok_news = NewsAgentOutput(
        status="unavailable",
        overall_sentiment="neutral",
        summary="No recent news.",
        report_markdown="### News\n- No recent headlines found.",
        execution_time_ms=5,
    )
    ok_risk = RiskAgentOutput(
        status="success",
        risk_level="LOW",
        summary="Low volatility.",
        report_markdown="### Risk\n- Low historical volatility.",
        execution_time_ms=20,
    )

    with (
        patch("app.agents.supervisor.yf.Ticker", return_value=mock_ticker),
        patch("app.services.fundamental_analysis.yf.Ticker", return_value=mock_ticker),
        patch("app.agents.supervisor.fetch_stock_news", return_value=[]),
        patch("app.agents.supervisor.settings.gemini_api_key", "dummy-key"),
        patch("app.agents.report_agent.call_llm_structured", return_value=(None, "offline", 5)),
        patch("app.agents.supervisor.run_fundamental_agent", side_effect=[fail_fund, ok_fund]) as m_fund,
        patch("app.agents.supervisor.run_technical_agent", return_value=ok_tech),
        patch("app.agents.supervisor.run_news_agent", return_value=ok_news),
        patch("app.agents.supervisor.run_risk_agent", return_value=ok_risk),
    ):
        state = execute_research_workflow("INFY", period="3mo")

    assert m_fund.call_count == 2
    assert state["retries"]["fundamental"] == 1
    assert state["agent_outputs"]["fundamental"]["status"] == "success"
    nodes_run = [entry["node"] for entry in state["execution_log"]]
    assert "retry_failed_agents" in nodes_run


def test_report_agent_flags_conflicts_and_limitations():
    with patch("app.agents.report_agent.call_llm_structured", return_value=(None, "offline", 5)):
        report = run_report_generation_agent(
            symbol="TCS.NS",
            company_name="Tata Consultancy Services",
            period="3mo",
            fundamentals={
                "valuation": {"pe_ratio": 28.0, "pb_ratio": None},
                "profitability": {"roe_pct": 42.0, "net_margin_pct": 19.0},
                "data_quality": {"missing_fields": ["pb_ratio"]},
            },
            technical={
                "latest_price": 3950.0,
                "indicators": {"sma20": 3880.0, "sma50": 3790.0, "rsi14": 64.0, "macd": 21.5},
                "signals": {"overall_trend": "upward"},
            },
            risk={"risk_level": "MODERATE", "metrics": {"max_drawdown_pct": -8.2, "annualized_volatility_pct": 19.4}},
            agent_outputs={
                "news": {"overall_sentiment": "negative"},
                "risk": {"conflicting_findings": []},
            },
            failed_agents=["news (unavailable)"],
            source_count=2,
        )

    assert report.status == "fallback"
    assert any("negative recent news sentiment" in c for c in report.conflicting_findings)
    assert any("pb_ratio" in lim for lim in report.limitations)
    assert any("news (unavailable)" in lim for lim in report.limitations)


def test_persistence_status_and_timestamp_helpers():
    assert _map_agent_status("success") == "success"
    assert _map_agent_status("fallback") == "success"
    assert _map_agent_status("unavailable") == "failed"
    assert _map_agent_status("unknown") == "failed"

    assert _normalize_timestamp("2026-05-01T10:00:00Z").startswith("2026-05-01T10:00:00")
    assert _normalize_timestamp("Fri, 01 May 2026 10:00:00 GMT").startswith("2026-05-01T10:00:00")
    assert _normalize_timestamp("not-a-date") is None


def test_save_research_run_posts_normalized_rows():
    mock_client = MagicMock()
    task_resp = MagicMock(status_code=201)
    task_resp.json.return_value = [{"id": "task-123"}]
    ok_resp = MagicMock(status_code=201, text="")
    patch_resp = MagicMock(status_code=204, text="")

    mock_client.__enter__.return_value = mock_client
    mock_client.post.side_effect = [task_resp, ok_resp, ok_resp, ok_resp]
    mock_client.patch.return_value = patch_resp

    sample_state = {
        "resolved": {"symbol": "INFY", "yfinance_symbol": "INFY.NS", "market": "NSE"},
        "agent_outputs": {
            "fundamental": {"status": "fallback", "execution_time_ms": 12},
            "technical": {"status": "success", "execution_time_ms": 15},
            "news": {"status": "unavailable", "execution_time_ms": 5},
            "risk": {"status": "success", "execution_time_ms": 18},
        },
        "source_documents": [
            {
                "agent_name": "news",
                "source_type": "google_rss",
                "title": "Infosys Q4 update",
                "source_url": "https://example.com/1",
                "published_at": "invalid-ts",
                "content_hash": "abc",
            }
        ],
        "report": {
            "status": "fallback",
            "report_markdown": "### Executive Summary\nSolid.",
            "executive_summary": "Solid quarter.",
            "recommendation": "BUY",
            "confidence_score": 0.72,
            "limitations": ["Short window"],
        },
        "retries": {},
        "failed_agents": [],
        "execution_log": [],
        "total_execution_ms": 120,
    }

    with (
        patch("app.db.persistence.httpx.Client", return_value=mock_client),
        patch("app.db.persistence.settings.supabase_url", "https://example.supabase.co"),
        patch("app.db.persistence.settings.supabase_service_key", "sb_publishable_test"),
    ):
        task_id = save_research_run("user-1", "jwt-token", "INFY", "3mo", sample_state)

    assert task_id == "task-123"
    assert mock_client.post.call_count == 4
    assert mock_client.patch.call_count == 1
    # Verify research_reports limitations serialized as TEXT and agent statuses mapped cleanly
    agent_payload = mock_client.post.call_args_list[1].kwargs["json"]
    statuses = {row["agent_name"]: row["status"] for row in agent_payload}
    assert statuses == {"fundamental": "success", "technical": "success", "news": "failed", "risk": "success", "supervisor": "success"}
    report_payload = mock_client.post.call_args_list[3].kwargs["json"]
    assert isinstance(report_payload["limitations"], str)
    assert report_payload["recommendation"] == "BUY"


def test_history_routes_auth_and_markdown_export():
    unauth = client.get("/api/history")
    assert unauth.status_code in (401, 403)

    fake_detail = {
        "task": {"id": "task-123", "ticker_symbol": "INFY", "requested_period": "3mo", "created_at": "2026-05-01T10:00:00Z"},
        "report": {"report_content": "### Executive Summary\nHold.", "recommendation": "HOLD", "confidence_score": 0.6, "created_at": "2026-05-01T10:00:00Z"},
        "agent_results": [],
        "source_documents": [{"title": "INFY OHLCV", "source_url": "https://finance.yahoo.com/quote/INFY.NS", "published_at": "2026-05-01T10:00:00Z"}],
    }
    app.dependency_overrides[verify_jwt] = lambda: {"sub": "user-42", "_raw_token": "tok"}
    try:
        with (
            patch("app.routers.history.list_user_history", return_value=[{"id": "task-123", "ticker_symbol": "INFY"}]),
            patch("app.routers.history.get_user_task_detail", return_value=fake_detail),
        ):
            hist_res = client.get("/api/history")
            assert hist_res.status_code == 200
            assert hist_res.json()["items"][0]["id"] == "task-123"

            exp_res = client.get("/api/history/task-123/export")
            assert exp_res.status_code == 200
            assert "text/markdown" in exp_res.headers["content-type"]
            assert "### Executive Summary" in exp_res.text
            assert "### Grounding Sources" in exp_res.text
    finally:
        app.dependency_overrides.pop(verify_jwt, None)


def test_analyze_endpoint_runs_supervisor_and_persists_when_signed_in():
    mock_ticker = _make_mock_ticker()
    app.dependency_overrides[optional_jwt] = lambda: {"sub": "user-42", "_raw_token": "tok"}
    try:
        with (
            patch("app.agents.supervisor.yf.Ticker", return_value=mock_ticker),
            patch("app.services.fundamental_analysis.yf.Ticker", return_value=mock_ticker),
            patch("app.agents.supervisor.fetch_stock_news", return_value=[]),
            patch("app.agents.llm_client.settings.gemini_api_key", ""),
            patch("app.agents.supervisor.settings.gemini_api_key", ""),
            patch("app.routers.agents.save_research_run", return_value="task-999") as m_save,
        ):
            res = client.get("/api/agents/analyze?symbol=INFY&period=3mo")
            assert res.status_code == 200
            body = res.json()
            assert body["task_id"] == "task-999"
            assert body["persisted"] is True
            assert body["report"]["recommendation"] in {"BUY", "HOLD", "SELL", "NEUTRAL"}
            assert "Advisory Verdict" in body["report"]["report_markdown"]
            assert len(body["source_documents"]) >= 2
            assert m_save.call_count == 1
    finally:
        app.dependency_overrides.pop(optional_jwt, None)


def test_decode_supabase_es256_jwt_uses_jwks():
    fake_jwks = {"keys": [{"kid": "k1", "alg": "ES256"}]}
    with (
        patch("app.routers.auth.jwt.get_unverified_header", return_value={"alg": "ES256", "kid": "k1"}),
        patch("app.routers.auth._get_jwks", return_value=fake_jwks),
        patch("app.routers.auth.jwt.decode", return_value={"sub": "u-es256", "email": "a@b.com"}) as m_decode,
    ):
        payload = _decode_supabase_jwt("header.payload.sig")
    assert payload["sub"] == "u-es256"
    assert m_decode.call_args.kwargs["algorithms"] == ["ES256"]


def test_fundamentals_recovers_when_yfinance_info_fails():
    from app.services.fundamental_analysis import fetch_and_compute_fundamentals

    mock_ticker = MagicMock()
    mock_ticker.info = {}
    mock_ticker.fast_info = {"lastPrice": 1204.0, "marketCap": 4876994682140.0}
    mock_ticker.income_stmt = pd.DataFrame()
    mock_ticker.balance_sheet = pd.DataFrame()

    screener_data = {
        "company_name": "Infosys Ltd",
        "price": 1204.0,
        "market_cap": 4886530000000.0,
        "pe_ratio": 15.4,
        "book_value": 244.0,
        "dividend_yield_pct": 3.99,
        "roe_pct": 31.9,
    }
    with (
        patch("app.services.fundamental_analysis.yf.Ticker", return_value=mock_ticker),
        patch("app.services.fundamental_analysis._fetch_screener_nse_snapshot", return_value=screener_data),
    ):
        res = fetch_and_compute_fundamentals("INFY.NS")

    assert res["valuation"]["current_price"] == 1204.0
    assert res["valuation"]["pe_ratio"] == 15.4
    assert res["valuation"]["pb_ratio"] == 4.93
    assert res["valuation"]["eps"] == 78.18
    assert res["profitability"]["roe_pct"] == 31.9


def test_market_cache_ttl_reuse():
    from app.services.market_cache import get_cached_bundle, set_cached_bundle

    set_cached_bundle("INFY.NS", "3mo", {"technical": {"latest_price": 1204.0}})
    hit = get_cached_bundle("infy.ns", "3mo", ttl_seconds=60.0)
    assert hit is not None and hit["technical"]["latest_price"] == 1204.0

    expired = get_cached_bundle("infy.ns", "3mo", ttl_seconds=-1.0)
    assert expired is None



