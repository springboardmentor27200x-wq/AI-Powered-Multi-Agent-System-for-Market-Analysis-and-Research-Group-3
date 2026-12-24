from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

from app import main


class BrokenEngine:
    def connect(self):
        raise SQLAlchemyError("database connection failed")


def test_health_reports_database_readiness(monkeypatch):
    engine = create_engine("sqlite://")
    monkeypatch.setattr(main, "engine", engine)
    try:
        response = main.health_check()
        assert response == {"status": "ok", "dependencies": {"database": "ok"}}
    finally:
        engine.dispose()


def test_health_returns_service_unavailable_when_database_fails(monkeypatch):
    from fastapi import HTTPException

    monkeypatch.setattr(main, "engine", BrokenEngine())
    try:
        main.health_check()
    except HTTPException as error:
        assert error.status_code == 503
        assert error.detail == "Database unavailable"
    else:
        raise AssertionError("Expected database readiness failure")
