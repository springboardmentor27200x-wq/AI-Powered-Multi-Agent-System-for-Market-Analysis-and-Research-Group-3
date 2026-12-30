from datetime import date
from unittest.mock import Mock, patch
import uuid

import pandas as pd
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import dependencies
from app.db.database import Base
from app.db.models import (
    AgentResult,
    ResearchReport,
    ResearchTask,
    SavedStock,
    SourceDocument,
    User,
)
from app.main import app
from app.routes import auth as auth_routes
from app.routes import news as news_routes
from app.routes import stock as stock_routes


@pytest.fixture

def isolated_database():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    try:
        yield engine, session_factory
    finally:
        engine.dispose()


@pytest.fixture

def api_client(isolated_database):
    _, session_factory = isolated_database

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[auth_routes.get_db] = override_get_db
    app.dependency_overrides[dependencies.get_db] = override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(auth_routes.get_db, None)
        app.dependency_overrides.pop(dependencies.get_db, None)


def test_required_tables_and_relationships_exist(isolated_database):
    engine, session_factory = isolated_database
    expected_tables = {
        "users",
        "research_tasks",
        "agent_results",
        "source_documents",
        "research_reports",
        "saved_stocks",
        "stock_history",
    }
    assert expected_tables <= set(inspect(engine).get_table_names())

    db = session_factory()
    try:
        user = User(email="research@example.com", username="research-user", password_hash="hash")
        task = ResearchTask(symbol="TCS.BO", range_mode="since_year", user=user)
        task.agent_results.append(AgentResult(agent_name="risk", result_json={"volatility": 0.2}))
        task.source_documents.append(
            SourceDocument(
                provider="marketaux",
                title="Example headline",
                url="https://example.test/article",
                snippet="Short provider snippet",
            )
        )
        task.research_report = ResearchReport(title="TCS research", executive_summary="Summary")
        user.saved_stocks.append(SavedStock(symbol="TCS.BO", company_name="TCS", exchange="BSE"))
        db.add(user)
        db.commit()

        assert user.research_tasks[0].agent_results[0].result_json == {"volatility": 0.2}
        assert user.research_tasks[0].source_documents[0].provider == "marketaux"
        assert user.research_tasks[0].research_report.title == "TCS research"
        assert user.saved_stocks[0].symbol == "TCS.BO"
    finally:
        db.close()


def test_saved_stock_is_unique_per_user(isolated_database):
    _, session_factory = isolated_database
    db = session_factory()
    try:
        user = User(email="unique@example.com", username="unique-user", password_hash="hash")
        user.saved_stocks.extend([
            SavedStock(symbol="AAPL"),
            SavedStock(symbol="AAPL"),
        ])
        db.add(user)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()


def test_date_range_modes_and_future_month_validation():
    today = date.today()
    start, end, label = stock_routes.resolve_date_range("since_year", 2010, 5, today.year, today.month)
    assert start == date(2010, 1, 1) and end is None and label == "Since 2010"

    start, end, label = stock_routes.resolve_date_range("current_year", 2015, 5, today.year, today.month)
    assert start == date(today.year, 1, 1) and end is None and label == f"Current year ({today.year})"

    start, end, label = stock_routes.resolve_date_range("calendar_year", 2015, 5, 2020, 1)
    assert start == date(2020, 1, 1) and end == date(2021, 1, 1) and label == "Calendar year 2020"

    start, end, label = stock_routes.resolve_date_range("month", 2015, 5, 2025, 3)
    assert start == date(2025, 3, 1) and end == date(2025, 4, 1) and label == "March 2025"

    if today.month < 12:
        with pytest.raises(HTTPException) as error:
            stock_routes.resolve_date_range("month", 2015, 5, today.year, 12)
        assert error.value.status_code == 422


def test_bse_history_falls_back_to_nse_and_cache_uses_range():
    stock_routes._research_cache.clear()
    requested_start = date(2015, 1, 1)
    calls = []

    def fake_price_points(symbol, start_date, end_date):
        calls.append((symbol, start_date, end_date))
        if symbol.endswith(".BO"):
            return [{"date": "2026-11-11", "close": 100.0}], None, {"status": "unusable"}
        return [
            {"date": "2015-01-02", "close": 50.0},
            {"date": "2026-11-11", "close": 100.0},
        ], None, {"status": "passed"}

    with patch.object(stock_routes, "fetch_price_points", side_effect=fake_price_points):
        result = stock_routes.fetch_stock_research("RELIANCE.BO", requested_start, None, "Since 2015")
        cached = stock_routes.fetch_stock_research("RELIANCE.BO", requested_start, None, "Since 2015")
        stock_routes.fetch_stock_research("RELIANCE.BO", date(2010, 1, 1), None, "Since 2010")

    assert result["data_symbol"] == "RELIANCE.NS"
    assert result["currency"] == "INR"
    assert result["range_label"] == "Since 2015"
    assert cached == result
    assert calls == [
        ("RELIANCE.BO", requested_start, None),
        ("RELIANCE.NS", requested_start, None),
        ("RELIANCE.BO", date(2010, 1, 1), None),
        ("RELIANCE.NS", date(2010, 1, 1), None),
    ]
    stock_routes._research_cache.clear()


def test_price_frame_validation_rejects_duplicate_and_inconsistent_ohlcv_rows():
    frame = pd.DataFrame(
        {
            "Open": [10, 10, 10, 10, 10, 10, 10],
            "High": [12, 12, 12, 9, 12, 12, 12],
            "Low": [8, 8, 8, 8, 8, 8, 8],
            "Close": [11, 11, 11, 11, None, 11, 11],
            "Volume": [100, 100, 100, 100, 100, -1, 100],
        },
        index=pd.to_datetime([
            "2025-01-01", "2025-01-02", "2025-01-02", "2025-01-03",
            "2025-01-04", "2025-01-05", "2025-01-06",
        ]),
    )

    points, quality = stock_routes.validate_price_frame(frame)

    assert [point["date"] for point in points] == ["2025-01-01", "2025-01-06"]
    assert quality["status"] == "passed_with_exclusions"
    assert quality["source_rows"] == 7
    assert quality["valid_rows"] == 2
    assert quality["rejected_rows"] == 5
    assert quality["duplicate_dates"] == 1
    assert quality["missing_fields"] == []


def test_price_frame_validation_reports_missing_ohlcv_fields_as_partial():
    frame = pd.DataFrame(
        {"Open": [10, 11], "High": [12, 13], "Low": [9, 10], "Close": [11, 12]},
        index=pd.to_datetime(["2025-01-01", "2025-01-02"]),
    )

    points, quality = stock_routes.validate_price_frame(frame)

    assert len(points) == 2
    assert quality["status"] == "partial"
    assert quality["missing_fields"] == ["Volume"]


def test_protected_research_endpoint_returns_selected_range(api_client, monkeypatch):
    username = "api-test-" + uuid.uuid4().hex[:8]
    unauthorized = api_client.get("/stock/research?symbol=IBM&range_mode=current_year")
    assert unauthorized.status_code == 401

    registered = api_client.post(
        "/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "testpass123"},
    )
    assert registered.status_code == 200
    login = api_client.post("/auth/login", json={"username": username, "password": "testpass123"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    points = [
        {"date": "2025-03-03", "close": 100.0},
        {"date": "2025-03-31", "close": 105.0},
    ]
    quality = {
        "status": "passed",
        "source_rows": 2,
        "valid_rows": 2,
        "rejected_rows": 0,
        "duplicate_dates": 0,
        "missing_fields": [],
        "checks": [],
    }
    monkeypatch.setattr(stock_routes, "fetch_price_points", lambda *_args: (points, None, quality))
    stock_routes._research_cache.clear()

    response = api_client.get(
        "/stock/research?symbol=IBM&range_mode=month&year=2025&month=3",
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["range_label"] == "March 2025"
    assert len(response.json()["points"]) == 2
    assert response.json()["data_quality"]["status"] == "passed"
    stock_routes._research_cache.clear()


def test_user_watchlist_and_recent_stock_history(api_client, monkeypatch):
    username = "portfolio-test-" + uuid.uuid4().hex[:8]
    registered = api_client.post(
        "/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "testpass123"},
    )
    assert registered.status_code == 200
    login = api_client.post("/auth/login", json={"username": username, "password": "testpass123"})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    saved = api_client.post(
        "/portfolio/watchlist",
        json={"symbol": "RELIANCE.NS", "company_name": "Reliance Industries"},
        headers=headers,
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["company_name"] == "Reliance Industries"
    assert api_client.get("/portfolio/watchlist", headers=headers).json()[0]["symbol"] == "RELIANCE.NS"
    assert api_client.post(
        "/portfolio/watchlist",
        json={"symbol": "RELIANCE.NS"},
        headers=headers,
    ).status_code == 201

    monkeypatch.setattr(
        stock_routes,
        "fetch_stock_research",
        lambda *_args, **_kwargs: {
            "symbol": "RELIANCE.NS",
            "data_symbol": "RELIANCE.NS",
            "range_label": "Current year",
            "currency": "INR",
            "price": 100.0,
            "change": None,
            "change_percent": None,
            "points": [{"date": "2026-11-18", "open": 99.0, "high": 101.0, "low": 98.0, "close": 100.0, "volume": 12345}],
            "data_quality": {"status": "passed"},
            "source": "test provider",
        },
    )
    for _ in range(2):
        response = api_client.get("/stock/research?symbol=RELIANCE.NS", headers=headers)
        assert response.status_code == 200, response.text

    recent = api_client.get("/portfolio/history", headers=headers)
    assert recent.status_code == 200, recent.text
    assert recent.json()[0]["symbol"] == "RELIANCE.NS"
    assert recent.json()[0]["view_count"] == 2

    removed = api_client.delete("/portfolio/watchlist/RELIANCE.NS", headers=headers)
    assert removed.status_code == 204
    assert api_client.get("/portfolio/watchlist", headers=headers).json() == []
    assert api_client.delete("/portfolio/history", headers=headers).status_code == 204
    assert api_client.get("/portfolio/history", headers=headers).json() == []


def test_company_news_endpoint_filters_caches_and_returns_attribution(api_client, monkeypatch):
    username = "news-test-" + uuid.uuid4().hex[:8]
    registered = api_client.post(
        "/auth/register",
        json={"email": f"{username}@example.com", "username": username, "password": "testpass123"},
    )
    assert registered.status_code == 200
    login = api_client.post("/auth/login", json={"username": username, "password": "testpass123"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response_mock = Mock()
    response_mock.raise_for_status.return_value = None
    response_mock.json.return_value = {
        "results": [{
            "article_id": "news-1",
            "title": "Reliance announces quarterly results",
            "description": "A short source-provided summary.",
            "link": "https://news.example/reliance-results",
            "source_name": "news.example",
            "pubDate": "2026-11-12T10:00:00Z",
            "sentiment_stats": {"positive": 70, "negative": 30},
        }],
    }
    monkeypatch.setattr(news_routes, "NEWSDATA_API_KEY", "test-only-token")
    news_routes._news_cache.clear()
    with patch("app.routes.news.requests.get", return_value=response_mock) as provider:
        response = api_client.get("/news/company?symbol=RELIANCE.NS", headers=headers)
        cached_response = api_client.get("/news/company?symbol=RELIANCE.NS", headers=headers)

    assert response.status_code == 200, response.text
    article = response.json()["articles"][0]
    assert article["title"] == "Reliance announces quarterly results"
    assert article["source"] == "news.example"
    assert article["url"].startswith("https://")
    assert article["sentiment"] == 0.4
    assert cached_response.json() == response.json()
    assert provider.call_count == 1
    assert provider.call_args.kwargs["params"]["q"] == "RELIANCE"
    assert provider.call_args.kwargs["params"]["size"] == news_routes.ARTICLES_PER_PAGE
    news_routes._news_cache.clear()

    monkeypatch.setattr(news_routes, "NEWSDATA_API_KEY", "")
    missing_token = api_client.get("/news/company?symbol=TCS.BO", headers=headers)
    assert missing_token.status_code == 503
    assert "NEWSDATA_API_KEY" in missing_token.json()["detail"]


def test_company_news_replaces_paid_plan_placeholder_with_description():
    articles = news_routes._normalize_articles([
        {
            "article_id": "news-with-description",
            "title": "Company update",
            "ai_summary": "ONLY AVAILABLE IN PAID PLANS",
            "description": "A publisher-provided summary.",
            "link": "https://news.example/company-update",
        },
        {
            "article_id": "news-without-description",
            "title": "Market update",
            "ai_summary": "ONLY AVAILABLE IN PAID PLANS",
            "description": "ONLY AVAILABLE IN PAID PLANS",
            "link": "https://news.example/market-update",
        },
    ])

    assert articles[0]["snippet"] == "A publisher-provided summary."
    assert articles[1]["snippet"] == ""


def test_stale_company_news_snapshot_hides_paid_plan_placeholder(monkeypatch):
    def provider_unavailable(*_args, **_kwargs):
        raise HTTPException(status_code=503, detail="provider unavailable")

    snapshot = {
        "articles": [{
            "title": "Company update",
            "snippet": "ONLY AVAILABLE IN PAID PLANS",
        }],
    }
    monkeypatch.setattr(news_routes, "_fetch_company_news_live", provider_unavailable)
    monkeypatch.setattr(news_routes, "load_snapshot", lambda *_args: (snapshot, date(2026, 12, 30)))

    result = news_routes.fetch_company_news("AAPL")

    assert result["stale"] is True
    assert result["articles"][0]["snippet"] == ""
