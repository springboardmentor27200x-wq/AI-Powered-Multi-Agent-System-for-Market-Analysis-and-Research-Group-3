import json
import sqlite3
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import database, main, supervisor
from app.market_data import MarketDataError
from app.schemas import AnomalyEvent, SourceInformation


@pytest.fixture
def api_client(tmp_path, monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough")
    database_path = tmp_path / "research.db"
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE research_tasks (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                market TEXT NOT NULL,
                requested_period TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            );
            CREATE TABLE agent_results (
                result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                agent_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'running', 'completed', 'failed')),
                output_json TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
            );
            CREATE TABLE source_documents (
                source_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                source_type TEXT NOT NULL,
                title TEXT,
                source_url TEXT,
                published_at TEXT,
                retrieved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                content_hash TEXT,
                FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
            );
            """
        )
    monkeypatch.setattr(main, "fetch_market_data", lambda symbol: _market_data(symbol))
    with TestClient(main.app) as client:
        response = client.post(
            "/api/auth/register",
            json={"email": "analyst@example.com", "password": "research-pass-123"},
        )
        assert response.status_code == 201
        yield client


def _market_data(symbol="TEST"):
    closes = [100 + index * 0.7 + index % 4 for index in range(70)]
    start = date(2026, 1, 1)
    dates = [(start + timedelta(days=index)).isoformat() for index in range(len(closes))]
    return {
        "symbol": symbol,
        "name": "Test Company",
        "currency": "USD",
        "exchange": "TEST",
        "sector": "Technology",
        "industry": "Software",
        "website": "https://example.com",
        "description": "Test company data.",
        "price": closes[-1],
        "previous_close": closes[-2],
        "market_cap": 1_000_000,
        "dates": dates,
        "closes": closes,
        "benchmark_closes": closes,
        "info": {
            "trailingPE": 20,
            "forwardPE": 18,
            "priceToBook": 4,
            "debtToEquity": 50,
            "currentRatio": 1.5,
            "returnOnEquity": 0.15,
            "profitMargins": 0.2,
            "revenueGrowth": 0.08,
            "earningsGrowth": 0.1,
        },
        "financial_history": [
            {
                "period_ended": "2025-12-31",
                "revenue": 1200,
                "net_income": 240,
                "operating_income": 300,
            },
            {
                "period_ended": "2024-12-31",
                "revenue": 1000,
                "net_income": 180,
                "operating_income": 240,
            },
        ],
        "news": [
            {
                "title": "Test Company reports earnings growth",
                "url": "https://example.com/news",
                "source": "Example Finance",
                "published_at": "2026-11-14T01:00:00+00:00",
                "summary": "Revenue growth was reported.",
            }
        ],
        "news_source": "Example Finance",
        "data_warnings": [],
        "news_unavailable": False,
        "latest_price_date": dates[-1],
        "as_of": "2026-11-15T00:00:00+00:00",
    }


@pytest.mark.parametrize(
    ("path", "agent"),
    [
        ("/api/agents/fundamental", "fundamental"),
        ("/api/agents/technical", "technical"),
        ("/api/agents/news", "news_sentiment"),
        ("/api/agents/risk", "risk"),
    ],
)
def test_agent_endpoints_validate_and_persist_structured_results(
    api_client, path, agent
):
    response = api_client.post(path, json={"symbol": "test"})
    assert response.status_code == 200
    body = response.json()
    assert body["agent"] == agent
    assert body["symbol"] == "TEST"
    assert body["status"] in {"completed", "partial", "unavailable"}
    assert "summary" in body
    assert "key_findings" in body
    assert "sources" in body
    assert "warnings" in body

    with sqlite3.connect(database.DATABASE_PATH) as connection:
        saved = connection.execute(
            "SELECT agent_name, status, output_json FROM agent_results"
        ).fetchone()
        assert saved[:2] == (agent, "completed")
        assert json.loads(saved[2])["symbol"] == "TEST"


def test_news_endpoint_persists_its_source_document(api_client):
    response = api_client.post("/api/agents/news", json={"symbol": "TEST"})
    assert response.status_code == 200
    with sqlite3.connect(database.DATABASE_PATH) as connection:
        assert connection.execute("SELECT COUNT(*) FROM agent_results").fetchone()[0] == 1
        assert connection.execute(
            "SELECT agent_name FROM agent_results"
        ).fetchone()[0] == "news_sentiment"
        assert connection.execute("SELECT COUNT(*) FROM source_documents").fetchone()[0] == 1
        saved_source = connection.execute(
            "SELECT source_url, published_at FROM source_documents"
        ).fetchone()
        assert saved_source == (
            "https://example.com/news",
            "2026-11-14T01:00:00+00:00",
        )


def test_news_unavailable_is_reported_as_structured_unavailable_result(api_client, monkeypatch):
    data = _market_data()
    data["news"] = []
    data["news_source"] = "Unavailable"
    data["news_unavailable"] = True
    data["data_warnings"] = ["Google News fallback is unavailable."]
    monkeypatch.setattr(main, "fetch_market_data", lambda symbol: data)

    response = api_client.post("/api/agents/news-sentiment", json={"symbol": "TEST"})
    assert response.status_code == 200
    assert response.json()["status"] == "unavailable"
    assert response.json()["articles"] == []
    assert any("unavailable" in warning.lower() for warning in response.json()["warnings"])


def test_supervised_research_returns_and_persists_consolidated_report(api_client):
    response = api_client.post("/api/research", json={"symbol": "test"})

    assert response.status_code == 200, response.text
    report = response.json()
    assert report["symbol"] == "TEST"
    assert report["task_id"] > 0
    assert report["fundamental"]["agent"] == "fundamental"
    assert report["technical"]["agent"] == "technical"
    assert report["news"]["agent"] == "news_sentiment"
    assert report["risk"]["agent"] == "risk"
    assert report["anomalies"]["agent"] == "market_anomaly"
    assert report["relationships"]["agent"] == "hidden_connections"
    assert report["signal_accountability"]["signal"] in {
        "Bullish",
        "Bearish",
        "Neutral",
        "Insufficient data",
    }
    assert report["evidence"]
    assert report["executive_summary"]
    assert report["sources"]
    assert all(source["url"].startswith("https://") for source in report["sources"])

    with sqlite3.connect(database.DATABASE_PATH) as connection:
        saved_agents = connection.execute(
            "SELECT agent_name FROM agent_results WHERE task_id = ? ORDER BY agent_name",
            (report["task_id"],),
        ).fetchall()
        saved_report = connection.execute(
            "SELECT report_content FROM research_reports WHERE task_id = ?",
            (report["task_id"],),
        ).fetchone()
    assert [row[0] for row in saved_agents] == [
        "evidence_verification",
        "fundamental",
        "hidden_connections",
        "market_anomaly",
        "news_sentiment",
        "prediction_accountability",
        "risk",
        "technical",
    ]
    assert json.loads(saved_report[0])["symbol"] == "TEST"

    with sqlite3.connect(database.DATABASE_PATH) as connection:
        task = connection.execute(
            "SELECT status, completed_at FROM research_tasks WHERE task_id = ?",
            (report["task_id"],),
        ).fetchone()
        source_urls = {
            row[0]
            for row in connection.execute(
                "SELECT source_url FROM source_documents WHERE task_id = ?",
                (report["task_id"],),
            )
        }
    assert task[0] == "completed"
    assert task[1]
    assert "https://finance.yahoo.com/quote/TEST/" in source_urls
    assert "https://example.com/news" in source_urls
    assert api_client.get(
        f"/api/research/evidence/{report['task_id']}"
    ).json()
    assert len(api_client.get("/api/timeline/TEST").json()) >= 70
    assert isinstance(api_client.get("/api/anomalies?symbol=TEST").json(), list)
    assert isinstance(api_client.get("/api/relationships/TEST").json(), list)

    history = api_client.get("/api/research/history")
    assert history.status_code == 200
    assert history.json()[0]["task_id"] == report["task_id"]
    assert history.json()[0]["symbol"] == "TEST"


def test_supervised_report_includes_conflicts_reported_by_risk_agent(
    api_client, monkeypatch
):
    build_risk_output = supervisor.build_risk_output
    monkeypatch.setattr(
        supervisor,
        "build_risk_output",
        lambda data: build_risk_output(data).model_copy(
            update={"conflicting_findings": ["Risk agent identified a mixed signal."]}
        ),
    )

    response = api_client.post("/api/research", json={"symbol": "TEST"})

    assert response.status_code == 200
    assert "Risk agent identified a mixed signal." in response.json()[
        "conflicting_findings"
    ]


def test_supervised_research_persists_anomaly_source_urls(api_client, monkeypatch):
    build_anomaly_analysis = supervisor.build_anomaly_analysis

    def analysis_with_linked_news(data):
        analysis = build_anomaly_analysis(data)
        event = AnomalyEvent(
            symbol=data["symbol"],
            event_date=data["latest_price_date"],
            anomaly_type="price_movement",
            severity="moderate",
            observed_value=0.2,
            expected_value=0.01,
            z_score=3.0,
            explanation="An unusual historical price movement.",
            related_news=[
                SourceInformation(
                    source="Example News",
                    source_type="financial_news",
                    url="https://example.com/market-event",
                )
            ],
        )
        return analysis.model_copy(update={"events": [event]})

    monkeypatch.setattr(
        supervisor, "build_anomaly_analysis", analysis_with_linked_news
    )

    response = api_client.post("/api/research", json={"symbol": "TEST"})

    assert response.status_code == 200, response.text
    timeline = api_client.get("/api/timeline/TEST")
    assert timeline.status_code == 200
    anomaly = next(item for item in timeline.json() if item["event_type"] == "anomaly")
    assert anomaly["evidence"] == ["https://example.com/market-event"]


def test_database_connection_translates_sqlite_placeholders_for_postgresql():
    class FakePostgresConnection:
        def execute(self, statement, parameters):
            self.statement = statement
            self.parameters = parameters
            return self

    connection = FakePostgresConnection()
    adapter = database.DatabaseConnection(connection, is_postgres=True)

    adapter.execute("SELECT * FROM users WHERE email = ?", ("analyst@example.com",))

    assert connection.statement == "SELECT * FROM users WHERE email = %s"
    assert connection.parameters == ("analyst@example.com",)


def test_health_checks_database_and_reports_request_timing(api_client):
    response = api_client.get(
        "/api/health",
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    timing = response.headers["server-timing"]
    assert timing.startswith("app;dur=")
    assert float(timing.removeprefix("app;dur=")) >= 0
    assert response.headers["access-control-expose-headers"] == "Server-Timing"


def test_health_reports_database_unavailable(api_client, monkeypatch):
    def fail_connection():
        raise sqlite3.OperationalError("database is offline")

    monkeypatch.setattr(main, "get_connection", fail_connection)

    response = api_client.get("/api/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database unavailable"


def test_cors_allows_configured_frontend_origin_and_rejects_other_origins(api_client):
    allowed = api_client.options(
        "/api/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    rejected = api_client.options(
        "/api/health",
        headers={
            "Origin": "https://untrusted.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-origin" not in rejected.headers


def test_saved_stocks_are_idempotent_and_private_to_each_user(api_client):
    first = api_client.post("/api/stocks/saved", json={"symbol": "test"})
    duplicate = api_client.post("/api/stocks/saved", json={"symbol": "TEST"})
    assert first.status_code == 200
    assert first.json()["symbol"] == "TEST"
    assert duplicate.json()["symbol"] == "TEST"
    assert api_client.get("/api/stocks/saved").json() == [first.json()]

    with TestClient(main.app) as another_client:
        registered = another_client.post(
            "/api/auth/register",
            json={"email": "second@example.com", "password": "research-pass-456"},
        )
        assert registered.status_code == 201
        assert another_client.get("/api/stocks/saved").json() == []
        assert another_client.delete("/api/stocks/saved/TEST").status_code == 404

    removed = api_client.delete("/api/stocks/saved/TEST")
    assert removed.status_code == 200
    assert removed.json() == {"removed": True, "symbol": "TEST"}
    assert api_client.get("/api/stocks/saved").json() == []


def test_report_retrieval_checks_task_ownership(api_client):
    report_response = api_client.post("/api/research", json={"symbol": "TEST"})
    assert report_response.status_code == 200
    report = report_response.json()

    retrieved = api_client.get(f"/api/research/reports/{report['task_id']}")
    assert retrieved.status_code == 200
    assert retrieved.json() == report

    with TestClient(main.app) as another_client:
        another_client.post(
            "/api/auth/register",
            json={"email": "report-owner@example.com", "password": "research-pass-789"},
        )
        assert another_client.get(
            f"/api/research/reports/{report['task_id']}"
        ).status_code == 404
    assert api_client.get("/api/research/reports/999999").status_code == 404


def test_database_initialization_creates_all_required_tables(tmp_path, monkeypatch):
    fresh_path = tmp_path / "fresh.db"
    monkeypatch.setattr(database, "DATABASE_PATH", fresh_path)

    database.initialize_database()

    with sqlite3.connect(fresh_path) as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        schema_version = connection.execute(
            "SELECT version FROM schema_migrations"
        ).fetchone()[0]
    assert {
        "users",
        "research_tasks",
        "agent_results",
        "source_documents",
        "research_reports",
        "saved_stocks",
        "auth_sessions",
        "schema_migrations",
        "anomaly_events",
        "simulation_scenarios",
        "company_relationships",
        "evidence_records",
        "prediction_history",
        "prediction_evaluations",
        "company_timeline_events",
        "user_research_preferences",
    }.issubset(tables)
    assert schema_version == "001_intelligence_layer"


def test_saved_stock_functions_read_legacy_ticker_column(tmp_path, monkeypatch):
    legacy_path = tmp_path / "legacy.db"
    monkeypatch.setattr(database, "DATABASE_PATH", legacy_path)
    with sqlite3.connect(legacy_path) as connection:
        connection.executescript(
            """
            CREATE TABLE users (
                user_id INTEGER PRIMARY KEY,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL
            );
            CREATE TABLE saved_stocks (
                saved_stock_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE (user_id, ticker)
            );
            INSERT INTO users (user_id, email, password_hash)
                VALUES (1, 'legacy@example.com', 'hash');
            INSERT INTO saved_stocks (user_id, ticker) VALUES (1, 'OLD');
            """
        )

    database.initialize_database()

    assert [stock.symbol for stock in database.get_saved_stocks(1)] == ["OLD"]
    assert database.save_stock(1, "NEW").symbol == "NEW"
    assert [stock.symbol for stock in database.get_saved_stocks(1)] == ["NEW", "OLD"]
    assert database.remove_saved_stock(1, "OLD")


def test_company_search_returns_provider_results_for_authenticated_user(api_client, monkeypatch):
    observed = {}

    def fake_search(query):
        observed["query"] = query
        return [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "exchange": "NasdaqGS",
                "quote_type": "EQUITY",
            },
            {
                "symbol": "APLE",
                "name": "Apple Hospitality REIT, Inc.",
                "exchange": "NYSE",
                "quote_type": "EQUITY",
            },
        ]

    monkeypatch.setattr(main, "search_stocks", fake_search)
    response = api_client.get("/api/stocks/search?q=Apple%20Inc")

    assert response.status_code == 200
    assert observed["query"] == "Apple Inc"
    assert [item["symbol"] for item in response.json()["results"]] == ["AAPL", "APLE"]
    assert response.json()["results"][0]["name"] == "Apple Inc."


def test_company_search_requires_auth_and_supports_single_character_tickers(
    api_client, monkeypatch
):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-secret-key-that-is-long-enough")
    unauthenticated = TestClient(main.app).get("/api/stocks/search?q=Apple")
    assert unauthenticated.status_code == 401

    monkeypatch.setattr(main, "search_stocks", lambda query: [])
    short_symbol = api_client.get("/api/stocks/search?q=A")
    assert short_symbol.status_code == 200
    assert short_symbol.json()["results"] == []

    empty = api_client.get("/api/stocks/search?q=")
    assert empty.status_code == 422


def test_authentication_uses_signed_jwt_and_rejects_tampering(api_client):
    token = api_client.cookies.get(main.SESSION_COOKIE)
    assert token is not None
    assert len(token.split(".")) == 3
    assert api_client.get("/api/auth/me").status_code == 200

    payload_segment = token.split(".")[1]
    tampered_payload = ("A" if payload_segment[0] != "A" else "B") + payload_segment[1:]
    tampered_token = ".".join((token.split(".")[0], tampered_payload, token.split(".")[2]))
    api_client.cookies.clear()
    api_client.cookies.set(main.SESSION_COOKIE, tampered_token)
    response = api_client.get("/api/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid or expired token"


def test_secure_session_cookie_supports_https_cross_origin_frontend(
    api_client, monkeypatch
):
    monkeypatch.setattr(main, "SECURE_COOKIE", True)

    response = api_client.post(
        "/api/auth/login",
        json={"email": "analyst@example.com", "password": "research-pass-123"},
    )

    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "secure" in cookie
    assert "samesite=none" in cookie


def test_company_search_provider_failure_is_reported(api_client, monkeypatch):
    def fail_search(query):
        raise MarketDataError("Stock search is temporarily unavailable")

    monkeypatch.setattr(main, "search_stocks", fail_search)
    response = api_client.get("/api/stocks/search?q=Apple")

    assert response.status_code == 502
    assert response.json()["detail"] == "Stock search is temporarily unavailable"


def test_invalid_symbol_and_market_provider_failure_are_reported(api_client, monkeypatch):
    invalid = api_client.post("/api/agents/fundamental", json={"symbol": "bad symbol"})
    assert invalid.status_code == 422

    def fail_market_data(symbol):
        raise MarketDataError("No price history is available")

    monkeypatch.setattr(main, "fetch_market_data", fail_market_data)
    failed = api_client.post("/api/agents/technical", json={"symbol": "TEST"})
    assert failed.status_code == 502
    assert "price history" in failed.json()["detail"]
    with sqlite3.connect(database.DATABASE_PATH) as connection:
        saved = connection.execute(
            "SELECT agent_name, status, error_message FROM agent_results"
        ).fetchone()
        assert saved == ("technical", "failed", "No price history is available")


def test_scenario_api_validates_and_persists_hypothetical_results(api_client):
    response = api_client.post(
        "/api/scenarios/TEST",
        json={
            "name": "Revenue stress",
            "revenue_change": -0.1,
            "interest_rate_change": 0.01,
            "operating_cost_change": 0.05,
            "market_drawdown": 0.2,
            "debt_change": 0.1,
        },
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["hypothetical"] is True
    assert result["scenario_id"] > 0
    assert "not forecasts" in result["assumptions"][-1]
    history = api_client.get("/api/scenarios?symbol=TEST")
    assert history.status_code == 200
    assert history.json()[0]["scenario_id"] == result["scenario_id"]


def test_preferences_are_saved_per_user_and_sync_saved_stocks(api_client):
    response = api_client.put(
        "/api/preferences",
        json={
            "investment_horizon": "long",
            "risk_tolerance": "low",
            "preferred_sectors": ["Technology"],
            "saved_stocks": ["aapl", "MSFT"],
            "research_preferences": {"include_news": True},
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["saved_stocks"] == ["AAPL", "MSFT"]
    assert response.json()["investment_horizon"] == "long"
    assert [item["symbol"] for item in api_client.get("/api/stocks/saved").json()] == [
        "AAPL",
        "MSFT",
    ]


def test_prediction_signal_history_is_immutable_until_forward_data_is_available(api_client):
    research = api_client.post("/api/research", json={"symbol": "TEST"})
    assert research.status_code == 200, research.text
    created = research.json()["signal_accountability"]
    history = api_client.get("/api/predictions")

    assert history.status_code == 200
    assert len(history.json()) == 1
    assert history.json()[0]["signal_date"] == created["signal_date"]
    assert history.json()[0]["baseline_price"] == created["baseline_price"]
    if created["signal"] in {"Bullish", "Bearish"}:
        evaluated = api_client.post(
            "/api/predictions/evaluate", json={"symbol": "TEST"}
        )
        assert evaluated.status_code == 503
        unchanged = api_client.get("/api/predictions").json()[0]
        assert unchanged["evaluation_status"] == "pending"
        assert unchanged["actual_return"] is None
