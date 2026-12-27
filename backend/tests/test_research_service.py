from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.models.models import (
    ResearchTask,
    AgentResult,
    ResearchReport,
    SourceDocument,
)
from app.services.research_service import create_research


def create_test_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine)()


def mock_report():
    return {
        "status": "completed",
        "fundamental_analysis": {"status": "completed"},
        "technical_analysis": {"status": "completed"},
        "news_analysis": {
            "status": "completed",
            "company_news": [
                {
                    "headline": "TCS reports strong growth",
                    "summary": "Company revenue increased.",
                    "url": "https://example.com/news",
                    "published_at": "2026-12-25T10:00:00Z",
                }
            ],
            "market_news": [],
        },
        "risk_analysis": {"status": "completed"},
        "key_observations": ["Test observation"],
        "limitations": ["Test limitation"],
        "errors": {},
    }


@patch("app.services.research_service.run_research")
def test_research_database_persistence(mock_run):
    mock_run.return_value = mock_report()
    db = create_test_db()

    try:
        result = create_research(db, "TCS.NS", "1y")
        task_id = result["task_id"]

        assert result["status"] == "completed"

        assert db.query(ResearchTask).filter_by(
            task_id=task_id
        ).count() == 1

        assert db.query(AgentResult).filter_by(
            task_id=task_id
        ).count() == 4

        assert db.query(ResearchReport).filter_by(
            task_id=task_id
        ).count() == 1

        assert db.query(SourceDocument).filter_by(
            task_id=task_id
        ).count() == 1

    finally:
        db.close()


@patch("app.services.research_service.run_research")
def test_duplicate_news_source(mock_run):
    report = mock_report()
    article = report["news_analysis"]["company_news"][0]
    report["news_analysis"]["market_news"] = [article]
    mock_run.return_value = report

    db = create_test_db()

    try:
        result = create_research(db, "TCS.NS", "1y")

        assert db.query(SourceDocument).filter_by(
            task_id=result["task_id"]
        ).count() == 1

    finally:
        db.close()


@patch("app.services.research_service.run_research")
def test_research_failure_is_recorded(mock_run):
    mock_run.side_effect = RuntimeError("Research failed")
    db = create_test_db()

    try:
        try:
            create_research(db, "TCS.NS", "1y")
        except RuntimeError:
            pass
        else:
            assert False, "Expected research to fail"

        task = db.query(ResearchTask).first()

        assert task.status == "failed"

    finally:
        db.close()