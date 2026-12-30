from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.analysis import agents
from app.analysis.schemas import StockAnalysis
from app.db.database import Base
from app.db.models import (
    AgentResult,
    AgentSetting,
    ResearchReport,
    ResearchTask,
    StockHistory,
    User,
)
from app.routes import admin as admin_routes
from app.analysis.supervisor import _run_technical_agent
import pandas as pd


def test_admin_metrics_use_existing_research_records():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    db = session_factory()
    try:
        user = User(email="admin-metrics@example.com", username="admin-metrics", password_hash="hash")
        db.add(user)
        db.flush()
        task = ResearchTask(user_id=user.id, symbol="TCS.NS", range_mode="since_year", status="completed")
        db.add(task)
        db.flush()
        finished_at = datetime.now(timezone.utc)
        db.add_all([
            StockHistory(user_id=user.id, symbol="TCS.NS", view_count=5),
            AgentResult(
                research_task_id=task.id,
                agent_name="fundamental",
                status="completed",
                started_at=finished_at - timedelta(milliseconds=150),
                completed_at=finished_at,
            ),
            ResearchReport(research_task_id=task.id, title="TCS report", report_json={"summary": "saved"}),
        ])
        db.commit()

        overview = admin_routes.overview(db=db, _=None)
        agent_rows = admin_routes.agents(db=db, _=None)

        assert overview["platform_statistics"]["stock_searches"] == 5
        assert overview["platform_statistics"]["ai_agent_executions"] == 1
        fundamental = next(item for item in agent_rows if item["name"] == "fundamental")
        assert fundamental["total_executions"] == 1
        assert fundamental["successful_executions"] == 1
        assert fundamental["recent"][0]["symbol"] == "TCS.NS"
        assert fundamental["recent"][0]["duration_ms"] == 150
    finally:
        db.close()
        engine.dispose()


def test_disabled_agent_returns_schema_valid_unavailable_result():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine)
    db = session_factory()
    try:
        db.add(AgentSetting(
            agent_name="technical",
            display_name="Technical Agent",
            description="Technical indicators",
            enabled=False,
        ))
        db.commit()
        closes = pd.Series(
            range(100, 140),
            index=pd.bdate_range("2025-01-01", periods=40),
            dtype=float,
        )
        context = {
            "symbol": "TCS.NS",
            "data_symbol": "TCS.NS",
            "technical_closes": closes,
            "start": closes.index[0].date(),
            "closes": closes,
            "info": {},
            "fundamental_error": None,
            "news_result": None,
            "news_error": None,
        }
        technical = _run_technical_agent({"db": db, "context": context})["technical"]
        result = {
            "symbol": "TCS.NS",
            "data_symbol": "TCS.NS",
            "fundamental": agents.fundamental_agent({}),
            "technical": technical,
            "news": agents.news_agent("TCS.NS", unavailable_reason="test"),
            "risk": agents.risk_agent(closes),
        }

        assert technical["status"] == "unavailable"
        assert "disabled" in technical["limitations"][-1]
        assert StockAnalysis.model_validate(result).technical.status == "unavailable"
    finally:
        db.close()
        engine.dispose()
