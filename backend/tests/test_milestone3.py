import uuid

import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import dependencies
from app.analysis.agents import fundamental_agent, news_agent, risk_agent, technical_agent
from app.analysis import agents as analysis_agents
from app.analysis.supervisor import _describe_risk, build_research_report, research_workflow
from app import evaluation
from app.db.database import Base, normalize_database_url
from app.db.models import AgentResult, ResearchReport, ResearchTask, SourceDocument, User
from app.main import app
from app.routes import analysis as analysis_routes
from app.routes import auth as auth_routes
from app.routes import stock as stock_routes


@pytest.fixture
def api_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[auth_routes.get_db] = override_get_db
    app.dependency_overrides[dependencies.get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session_factory
    app.dependency_overrides.pop(auth_routes.get_db, None)
    app.dependency_overrides.pop(dependencies.get_db, None)
    engine.dispose()


def auth_headers(client):
    username = "milestone3-" + uuid.uuid4().hex[:8]
    client.post("/auth/register", json={
        "email": f"{username}@example.com", "username": username, "password": "testpass123",
    }).raise_for_status()
    token = client.post("/auth/login", json={
        "username": username, "password": "testpass123",
    }).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def sample_analysis(symbol="RELIANCE.NS"):
    closes = pd.Series(range(100, 150), index=pd.bdate_range("2025-01-01", periods=50), dtype=float)
    article = {"id": "news-1", "title": "Company update", "snippet": "A provider summary.",
               "source": "Example News", "url": "https://example.test/news", "published_at": None,
               "sentiment": 0.2}
    return {
        "symbol": symbol, "data_symbol": symbol,
        "fundamental": fundamental_agent({"trailingPE": 20.0, "priceToBook": 3.0, "returnOnEquity": 0.12}),
        "technical": technical_agent(closes),
        "news": news_agent(symbol, {"articles": [article, article], "window_days": 2}),
        "risk": risk_agent(closes),
    }


def sample_context(symbol="RELIANCE.NS"):
    analysis = sample_analysis(symbol)
    return {
        "symbol": symbol, "data_symbol": symbol, "start": pd.Timestamp("2025-01-01").date(),
        "info": {"trailingPE": 20.0, "priceToBook": 3.0, "returnOnEquity": 0.12},
        "fundamental_error": None,
        "news_result": {"articles": analysis["news"]["data"]["articles"], "window_days": 2},
        "news_error": None,
        "technical_closes": pd.Series(range(100, 150), index=pd.bdate_range("2025-01-01", periods=50), dtype=float),
        "closes": pd.Series(range(100, 150), index=pd.bdate_range("2025-01-01", periods=50), dtype=float),
    }


def test_task_returns_completed_report_and_persists_agent_results_and_sources(api_client, monkeypatch):
    client, session_factory = api_client
    headers = auth_headers(client)
    monkeypatch.setattr(analysis_routes, "prepare_stock_analysis_context", lambda **_kwargs: sample_context())
    monkeypatch.setattr(stock_routes, "fetch_stock_research", lambda *_args, **_kwargs: {
        "symbol": "RELIANCE.NS", "data_symbol": "RELIANCE.NS", "currency": "INR",
        "price": 149.0, "change": 1.0, "change_percent": "+0.68%",
        "points": [{"date": "2025-03-11", "close": 149.0}],
    })

    response = client.post("/research/tasks", headers=headers, json={"symbol": "RELIANCE.NS"})
    assert response.status_code == 201, response.text
    assert float(response.headers["X-Response-Time-Ms"]) >= 0
    assert "app;dur=" in response.headers["Server-Timing"]
    result = response.json()
    assert result["status"] == "completed"
    assert {item["agent_name"] for item in result["agent_results"]} == {
        "fundamental", "technical", "news", "risk",
    }
    assert result["research_report"]["report_json"]["overall_status"] == "completed"
    assert result["research_report"]["report_json"]["news"]["article_count"] == 2
    report_json = result["research_report"]["report_json"]
    assert report_json["performance"]["workflow_duration_ms"] >= 0
    assert report_json["news"]["articles"][0]["url"].startswith("https://")
    assert report_json["news"]["articles"][0]["source_id"] in {
        source["id"] for source in report_json["sources"]
    }
    assert report_json["sources"][0]["retrieved_at"] == report_json["generated_at"]
    assert all("source_ids" in claim for claim in report_json["citation_claims"])

    reopened = client.get(f"/research/tasks/{result['id']}", headers=headers)
    assert reopened.status_code == 200
    assert reopened.json()["research_report"]["report_json"] == result["research_report"]["report_json"]
    other_headers = auth_headers(client)
    assert client.get(f"/research/tasks/{result['id']}", headers=other_headers).status_code == 404

    db = session_factory()
    try:
        task = db.query(ResearchTask).one()
        assert task.status == "completed"
        assert db.query(AgentResult).filter_by(research_task_id=task.id).count() == 4
        assert db.query(ResearchReport).filter_by(research_task_id=task.id).count() == 1
        assert db.query(SourceDocument).filter_by(research_task_id=task.id).count() == 1
    finally:
        db.close()

    monkeypatch.setattr(evaluation, "SessionLocal", session_factory)
    metrics = evaluation.collect_metrics(limit=10)
    assert metrics["sample_size"] == 1
    assert metrics["completion_rate"] == 1.0
    assert metrics["workflow_duration_ms"]["sample_size"] == 1
    assert metrics["news_article_attribution"]["metadata_coverage"] == 0.0
    assert metrics["report_claim_citation_coverage"]["coverage"] == 1.0


def test_task_records_failed_status_when_agent_pipeline_raises(api_client, monkeypatch):
    client, session_factory = api_client
    headers = auth_headers(client)

    attempts = {"count": 0}

    def unavailable(**_kwargs):
        attempts["count"] += 1
        raise HTTPException(status_code=502, detail="Price provider unavailable")

    monkeypatch.setattr(analysis_routes, "prepare_stock_analysis_context", unavailable)
    response = client.post("/research/tasks", headers=headers, json={"symbol": "RELIANCE.NS"})
    assert response.status_code == 502
    task_response = client.get("/research/tasks", headers=headers)
    assert task_response.status_code == 200
    task = task_response.json()[0]
    assert task["status"] == "failed"
    assert task["error_message"] == "Price provider unavailable"
    assert task["agent_results"] == []
    assert attempts["count"] == 3

    db = session_factory()
    try:
        persisted = db.query(ResearchTask).one()
        assert persisted.status == "failed"
        assert persisted.research_report is None
    finally:
        db.close()


def test_task_records_failed_status_when_agent_node_raises(api_client, monkeypatch):
    client, session_factory = api_client
    headers = auth_headers(client)
    monkeypatch.setattr(analysis_routes, "prepare_stock_analysis_context", lambda **_kwargs: sample_context())

    def broken_agent(_info):
        raise RuntimeError("unexpected agent crash")

    monkeypatch.setattr(analysis_agents, "fundamental_agent", broken_agent)
    response = client.post("/research/tasks", headers=headers, json={"symbol": "RELIANCE.NS"})
    assert response.status_code == 502

    listed = client.get("/research/tasks", headers=headers)
    assert listed.status_code == 200
    task = listed.json()[0]
    assert task["status"] == "failed"
    assert task["error_message"] == "Research workflow stage failed after bounded retries."
    assert task["agent_results"] == []
    assert task["research_report"] is None

    db = session_factory()
    try:
        persisted = db.query(ResearchTask).one()
        assert persisted.status == "failed"
    finally:
        db.close()


def test_workflow_retries_transient_analysis_failure_and_persists_report(api_client, monkeypatch):
    client, _session_factory = api_client
    headers = auth_headers(client)
    attempts = {"count": 0}

    def transient_failure_then_success(**_kwargs):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise HTTPException(status_code=502, detail="Temporary provider failure")
        return sample_context()

    monkeypatch.setattr(analysis_routes, "prepare_stock_analysis_context", transient_failure_then_success)
    monkeypatch.setattr(stock_routes, "fetch_stock_research", lambda *_args, **_kwargs: {
        "symbol": "RELIANCE.NS", "data_symbol": "RELIANCE.NS", "currency": "INR",
        "price": 149.0, "change": 1.0, "change_percent": "+0.68%",
        "points": [{"date": "2025-03-11", "close": 149.0}],
    })

    response = client.post("/research/tasks", headers=headers, json={"symbol": "RELIANCE.NS"})
    assert response.status_code == 201, response.text
    assert attempts["count"] == 2
    assert response.json()["status"] == "completed"
    assert response.json()["research_report"]["report_json"]["conflicting_findings"] == []


def test_report_identifies_conflicting_technical_signals_and_workflow_has_routing():
    analysis = sample_analysis()
    analysis["technical"]["data"]["latest"].update({"rsi_14": 75.0, "macd": 1.0, "macd_signal": 2.0})
    report = build_research_report(analysis, "Test range", {
        "price": 149.0, "currency": "INR", "points": [{"date": "2025-03-11", "close": 149.0}],
    })

    assert report["conflicting_findings"][0]["category"] == "technical"
    graph_nodes = research_workflow.get_graph().nodes
    assert {"analysis", "fundamental_agent", "technical_agent", "news_agent", "risk_agent",
            "validate_outputs", "price_snapshot", "report_generation", "persist_results"}.issubset(graph_nodes)


def test_executive_report_uses_agent_outputs_and_labels_coverage_not_forecast_confidence():
    analysis = sample_analysis()
    report = build_research_report(analysis, "Last 7 days", {
        "price": 149.0, "currency": "INR", "points": [{"date": "2025-03-11", "close": 149.0}],
    })

    executive = report["executive_report"]
    assert executive["evidence_coverage_percent"] == 100
    assert set(executive["agent_summaries"]) == {"fundamental", "technical", "news", "risk"}
    assert "not a price forecast" in executive["conclusion"]
    agents = executive["agent_summaries"]
    assert "peer, and growth context" in agents["fundamental"]["summary"]
    assert "peer benchmarks" in agents["fundamental"]["score_basis"]
    assert agents["fundamental"]["score"] == 62
    assert agents["news"]["score"] == 60
    assert agents["technical"]["score"] is not None
    assert agents["risk"]["score"] is not None
    assert agents["risk"]["score_label"] == "Lower measured risk"
    assert "100 times reported ROE" in agents["fundamental"]["score_basis"]
    assert "70 or above" in agents["technical"]["score_basis"]


def test_risk_summary_preserves_drawdown_sign_and_uses_clear_grammar():
    summary = _describe_risk({
        "observations": 2959,
        "annualized_volatility": 0.2578,
        "historical_var_95_daily": 0.0234,
        "max_drawdown": -0.4934,
    })

    assert summary.startswith("Risk measures use 2,959 daily-return observations:")
    assert "drawdown is -49.34%" in summary


def test_agent_scores_are_withheld_when_supporting_data_is_insufficient():
    analysis = sample_analysis()
    analysis["fundamental"] = fundamental_agent({"trailingPE": 20.0})
    analysis["technical"]["data"]["latest"] = {
        "sma_20": None, "ema_20": None, "rsi_14": None,
        "macd": None, "macd_signal": None, "macd_histogram": None,
    }
    analysis["news"] = news_agent(analysis["symbol"], {"articles": [], "window_days": 7})
    analysis["risk"] = risk_agent(pd.Series([100.0, 101.0], index=pd.bdate_range("2025-01-01", periods=2)))
    report = build_research_report(analysis, "Last 7 days", {
        "price": 101.0, "currency": "INR", "points": [{"date": "2025-01-02", "close": 101.0}],
    })

    agents = report["executive_report"]["agent_summaries"]
    assert all(agents[name]["score"] is None for name in ("fundamental", "technical", "news", "risk"))
    assert all(agents[name]["score_tone"] == "unscored" for name in agents)
    assert "at least 20 daily-return observations" in agents["risk"]["score_basis"]


def test_database_config_accepts_postgresql_urls_with_psycopg_driver():
    assert normalize_database_url("postgres://user:pass@localhost/db") == (
        "postgresql+psycopg://user:pass@localhost/db"
    )
    assert normalize_database_url("postgresql://user:pass@localhost/db") == (
        "postgresql+psycopg://user:pass@localhost/db"
    )


def test_agent_result_schema_accepts_partial_and_unavailable_statuses():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    db = session_factory()
    try:
        user = User(email="status-check@example.com", username="status-check", password_hash="hash")
        db.add(user)
        db.flush()
        task = ResearchTask(user_id=user.id, symbol="RELIANCE.NS", range_mode="since_year", status="running")
        db.add(task)
        db.flush()
        db.add_all([
            AgentResult(research_task_id=task.id, agent_name="news", attempt=1,
                        status="partial", result_json={}),
            AgentResult(research_task_id=task.id, agent_name="fundamental", attempt=1,
                        status="unavailable", result_json={}),
        ])
        db.commit()
        assert db.query(AgentResult).filter_by(research_task_id=task.id).count() == 2
    finally:
        db.close()
        engine.dispose()
