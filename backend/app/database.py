import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

from pydantic import BaseModel

from .intelligence import build_timeline_events
from .schemas import ResearchHistoryItem, ResearchReport, SavedStock


DATABASE_PATH = Path(
    os.environ.get(
        "STOCK_RESEARCH_DB",
        Path(__file__).resolve().parents[2] / "stock_research.db",
    )
)


class DatabaseConnection:
    def __init__(self, connection: Any, is_postgres: bool = False) -> None:
        self._connection = connection
        self.is_postgres = is_postgres

    def execute(self, statement: str, parameters: Sequence[Any] = ()) -> Any:
        if self.is_postgres:
            statement = statement.replace("?", "%s")
        return self._connection.execute(statement, parameters)


def _database_url() -> str | None:
    return (
        os.environ.get("STOCK_RESEARCH_DATABASE_URL")
        or os.environ.get("DATABASE_URL")
    )


@contextmanager
def get_connection() -> Iterator[DatabaseConnection]:
    database_url = _database_url()
    is_postgres = database_url is not None
    if is_postgres:
        if not database_url.startswith(("postgres://", "postgresql://")):
            raise ValueError(
                "STOCK_RESEARCH_DATABASE_URL must be a PostgreSQL connection URL"
            )
        import psycopg
        from psycopg.rows import dict_row

        connection = psycopg.connect(
            database_url.replace("postgres://", "postgresql://", 1),
            row_factory=dict_row,
            connect_timeout=10,
        )
    else:
        connection = sqlite3.connect(DATABASE_PATH, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
    try:
        with connection:
            yield DatabaseConnection(connection, is_postgres=is_postgres)
    finally:
        connection.close()


def initialize_database() -> None:
    if _database_url():
        _initialize_postgres_database()
        return

    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_tasks (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                market TEXT NOT NULL,
                requested_period TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                completed_at TEXT,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_results (
                result_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                agent_name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'running', 'completed', 'failed')),
                output_json TEXT,
                error_message TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS source_documents (
                source_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                source_type TEXT NOT NULL,
                title TEXT,
                source_url TEXT,
                published_at TEXT,
                retrieved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                content_hash TEXT,
                FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_stocks (
                user_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, symbol),
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS auth_sessions (
                session_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                token_hash TEXT NOT NULL UNIQUE,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_auth_sessions_expires_at "
            "ON auth_sessions(expires_at)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_research_tasks_user_created "
            "ON research_tasks(user_id, created_at DESC)"
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_reports (
                report_id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id INTEGER NOT NULL,
                report_content TEXT NOT NULL,
                summary TEXT,
                limitations TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (task_id) REFERENCES research_tasks(task_id) ON DELETE CASCADE
            )
            """
        )
        _initialize_intelligence_tables(connection, False)


def _initialize_postgres_database() -> None:
    statements = (
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS research_tasks (
            task_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            ticker TEXT NOT NULL,
            market TEXT NOT NULL,
            requested_period TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMPTZ
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS agent_results (
            result_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            agent_name TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'running', 'completed', 'failed')),
            output_json TEXT,
            error_message TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS source_documents (
            source_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            source_type TEXT NOT NULL,
            title TEXT,
            source_url TEXT,
            published_at TEXT,
            retrieved_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            content_hash TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS research_reports (
            report_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            report_content TEXT NOT NULL,
            summary TEXT,
            limitations TEXT,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS saved_stocks (
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            symbol TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (user_id, symbol)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS auth_sessions (
            session_id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            token_hash TEXT NOT NULL UNIQUE,
            expires_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_auth_sessions_expires_at
            ON auth_sessions(expires_at)
        """,
        """
        CREATE INDEX IF NOT EXISTS idx_research_tasks_user_created
            ON research_tasks(user_id, created_at DESC)
        """,
    )
    with get_connection() as connection:
        for statement in statements:
            connection.execute(statement)
        _initialize_intelligence_tables(connection, True)


def _initialize_intelligence_tables(
    connection: DatabaseConnection, is_postgres: bool
) -> None:
    identity = (
        "BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY"
        if is_postgres
        else "INTEGER PRIMARY KEY AUTOINCREMENT"
    )
    statements = (
        f"""
        CREATE TABLE IF NOT EXISTS anomaly_events (
            anomaly_id {identity},
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            symbol TEXT NOT NULL,
            event_date TEXT NOT NULL,
            anomaly_type TEXT NOT NULL CHECK (
                anomaly_type IN ('price_movement', 'volume', 'volatility')
            ),
            severity TEXT NOT NULL CHECK (severity IN ('low', 'moderate', 'high')),
            observed_value REAL NOT NULL,
            expected_value REAL NOT NULL,
            z_score REAL NOT NULL,
            explanation TEXT NOT NULL,
            context_json TEXT NOT NULL DEFAULT '[]',
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (task_id, symbol, event_date, anomaly_type)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS simulation_scenarios (
            scenario_id {identity},
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            task_id BIGINT REFERENCES research_tasks(task_id) ON DELETE SET NULL,
            symbol TEXT NOT NULL,
            scenario_name TEXT NOT NULL,
            baseline_json TEXT NOT NULL,
            inputs_json TEXT NOT NULL,
            output_json TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS company_relationships (
            relationship_id {identity},
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            source_symbol TEXT NOT NULL,
            target TEXT NOT NULL,
            relationship_type TEXT NOT NULL CHECK (
                relationship_type IN ('same_industry', 'same_sector', 'shared_news')
            ),
            confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            evidence_json TEXT NOT NULL DEFAULT '[]',
            explanation TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (task_id, source_symbol, target, relationship_type)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS evidence_records (
            evidence_id {identity},
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            subject_type TEXT NOT NULL CHECK (
                subject_type IN ('fact', 'calculation', 'interpretation', 'hypothesis')
            ),
            subject TEXT NOT NULL,
            statement TEXT NOT NULL,
            source_json TEXT,
            retrieved_at TEXT NOT NULL,
            supporting_json TEXT NOT NULL DEFAULT '[]',
            contradictory_json TEXT NOT NULL DEFAULT '[]',
            confidence REAL NOT NULL CHECK (confidence >= 0 AND confidence <= 1),
            freshness TEXT NOT NULL CHECK (freshness IN ('current', 'stale', 'unknown')),
            verification_status TEXT NOT NULL CHECK (
                verification_status IN ('source_linked', 'calculated', 'interpretation', 'unverified')
            ),
            content_hash TEXT,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (task_id, subject_type, subject)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS prediction_history (
            prediction_id {identity},
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            user_id BIGINT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            symbol TEXT NOT NULL,
            signal TEXT NOT NULL CHECK (
                signal IN ('Bullish', 'Bearish', 'Neutral', 'Insufficient data')
            ),
            signal_date TEXT NOT NULL,
            baseline_price REAL NOT NULL CHECK (baseline_price >= 0),
            horizon_sessions INTEGER NOT NULL CHECK (horizon_sessions > 0),
            snapshot_json TEXT NOT NULL,
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (task_id, symbol)
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS prediction_evaluations (
            evaluation_id {identity},
            prediction_id BIGINT NOT NULL UNIQUE
                REFERENCES prediction_history(prediction_id) ON DELETE CASCADE,
            actual_date TEXT NOT NULL,
            actual_price REAL NOT NULL CHECK (actual_price >= 0),
            actual_return REAL NOT NULL,
            direction_correct BOOLEAN,
            evaluated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS company_timeline_events (
            timeline_event_id {identity},
            task_id BIGINT NOT NULL REFERENCES research_tasks(task_id) ON DELETE CASCADE,
            symbol TEXT NOT NULL,
            event_date TEXT NOT NULL,
            event_type TEXT NOT NULL CHECK (
                event_type IN ('price', 'financial_result', 'news', 'anomaly', 'risk')
            ),
            title TEXT NOT NULL,
            summary TEXT NOT NULL,
            evidence_json TEXT NOT NULL DEFAULT '[]',
            created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (task_id, event_type, event_date, title)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS user_research_preferences (
            user_id BIGINT PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
            investment_horizon TEXT NOT NULL DEFAULT 'medium' CHECK (
                investment_horizon IN ('short', 'medium', 'long')
            ),
            risk_tolerance TEXT NOT NULL DEFAULT 'moderate' CHECK (
                risk_tolerance IN ('low', 'moderate', 'high')
            ),
            preferred_sectors_json TEXT NOT NULL DEFAULT '[]',
            saved_stocks_json TEXT NOT NULL DEFAULT '[]',
            research_preferences_json TEXT NOT NULL DEFAULT '{}',
            updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """,
        "CREATE INDEX IF NOT EXISTS idx_anomaly_events_symbol_date "
        "ON anomaly_events(symbol, event_date DESC)",
        "CREATE INDEX IF NOT EXISTS idx_scenarios_user_created "
        "ON simulation_scenarios(user_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_relationships_symbol "
        "ON company_relationships(source_symbol, target)",
        "CREATE INDEX IF NOT EXISTS idx_evidence_task_freshness "
        "ON evidence_records(task_id, freshness, retrieved_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_predictions_user_symbol "
        "ON prediction_history(user_id, symbol, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS idx_timeline_symbol_date "
        "ON company_timeline_events(symbol, event_date DESC)",
    )
    connection.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations "
        "(version TEXT PRIMARY KEY, applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP)"
    )
    for statement in statements:
        connection.execute(statement)
    connection.execute(
        "INSERT INTO schema_migrations (version) VALUES (?) "
        "ON CONFLICT (version) DO NOTHING",
        ("001_intelligence_layer",),
    )


def persist_agent_results(
    user_id: int,
    ticker: str,
    market: str,
    outputs: Sequence[BaseModel],
) -> int:
    completed_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO research_tasks
                (user_id, ticker, market, requested_period, status, completed_at)
            VALUES (?, ?, ?, ?, 'completed', ?)
            RETURNING task_id
            """,
            (user_id, ticker, market or "Unknown", "1y", completed_at),
        )
        task_id = cursor.fetchone()["task_id"]
        for output in outputs:
            payload = output.model_dump(mode="json")
            output_status = payload.get("status", "completed")
            connection.execute(
                """
                INSERT INTO agent_results
                    (task_id, agent_name, status, output_json, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    payload["agent"],
                    "failed" if output_status == "failed" else "completed",
                    json.dumps(payload, ensure_ascii=False, allow_nan=False),
                    payload.get("error_message"),
                ),
            )
            for article in payload.get("articles", []):
                source_url = article.get("url")
                if not source_url:
                    continue
                content_hash = hashlib.sha256(source_url.encode("utf-8")).hexdigest()
                connection.execute(
                    """
                    INSERT INTO source_documents
                        (task_id, source_type, title, source_url, published_at, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        "financial_news",
                        article.get("title"),
                        source_url,
                        article.get("published_at"),
                        content_hash,
                    ),
                )
    return task_id


def persist_research_run(
    user_id: int,
    ticker: str,
    market: str,
    outputs: Sequence[BaseModel],
    report: ResearchReport,
) -> int:
    completed_at = datetime.now(timezone.utc).isoformat()
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO research_tasks
                (user_id, ticker, market, requested_period, status)
            VALUES (?, ?, ?, ?, 'running')
            RETURNING task_id
            """,
            (user_id, ticker, market or "Unknown", "1y"),
        )
        task_id = cursor.fetchone()["task_id"]
        seen_sources: set[str] = set()
        for output in outputs:
            payload = output.model_dump(mode="json")
            output_status = payload.get("status", "completed")
            connection.execute(
                """
                INSERT INTO agent_results
                    (task_id, agent_name, status, output_json, error_message)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    task_id,
                    payload["agent"],
                    "failed" if output_status == "failed" else "completed",
                    json.dumps(payload, ensure_ascii=False, allow_nan=False),
                    payload.get("error_message"),
                ),
            )
            for source in payload.get("sources", []):
                source_url = source.get("url")
                if source_url and source_url not in seen_sources:
                    seen_sources.add(source_url)
                    content_hash = hashlib.sha256(
                        source_url.encode("utf-8")
                    ).hexdigest()
                    connection.execute(
                        """
                        INSERT INTO source_documents
                            (task_id, source_type, title, source_url, published_at, content_hash)
                        VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            task_id,
                            source.get("source_type", "source"),
                            source.get("source"),
                            source_url,
                            source.get("published_at"),
                            content_hash,
                        ),
                    )

        for article in report.news.articles:
            if article.url not in seen_sources:
                seen_sources.add(article.url)
                content_hash = hashlib.sha256(article.url.encode("utf-8")).hexdigest()
                connection.execute(
                    """
                    INSERT INTO source_documents
                        (task_id, source_type, title, source_url, published_at, content_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        task_id,
                        "financial_news",
                        article.title,
                        article.url,
                        article.published_at,
                        content_hash,
                    ),
                )

        payload = report.model_copy(update={"task_id": task_id}).model_dump(mode="json")
        connection.execute(
            """
            INSERT INTO research_reports (task_id, report_content, summary, limitations)
            VALUES (?, ?, ?, ?)
            """,
            (
                task_id,
                json.dumps(payload, ensure_ascii=False, allow_nan=False),
                report.executive_summary,
                json.dumps(report.limitations, ensure_ascii=False, allow_nan=False),
            ),
        )
        if report.anomalies:
            for event in report.anomalies.events:
                connection.execute(
                    """
                    INSERT INTO anomaly_events
                        (task_id, symbol, event_date, anomaly_type, severity,
                         observed_value, expected_value, z_score, explanation, context_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (task_id, symbol, event_date, anomaly_type) DO NOTHING
                    """,
                    (
                        task_id,
                        event.symbol,
                        event.event_date,
                        event.anomaly_type,
                        event.severity,
                        event.observed_value,
                        event.expected_value,
                        event.z_score,
                        event.explanation,
                        json.dumps(
                            [item.model_dump(mode="json") for item in event.related_news],
                            ensure_ascii=False,
                            allow_nan=False,
                        ),
                    ),
                )
        if report.relationships:
            for edge in report.relationships.edges:
                connection.execute(
                    """
                    INSERT INTO company_relationships
                        (task_id, source_symbol, target, relationship_type,
                         confidence, evidence_json, explanation)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT (task_id, source_symbol, target, relationship_type) DO NOTHING
                    """,
                    (
                        task_id,
                        edge.source_symbol,
                        edge.target,
                        edge.relationship_type,
                        edge.confidence,
                        json.dumps(
                            [item.model_dump(mode="json") for item in edge.evidence],
                            ensure_ascii=False,
                            allow_nan=False,
                        ),
                        edge.explanation,
                    ),
                )
        for evidence in report.evidence:
            connection.execute(
                """
                INSERT INTO evidence_records
                    (task_id, subject_type, subject, statement, source_json,
                     retrieved_at, supporting_json, contradictory_json, confidence,
                     freshness, verification_status, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_id, subject_type, subject) DO NOTHING
                """,
                (
                    task_id,
                    evidence.subject_type,
                    evidence.subject,
                    evidence.statement,
                    json.dumps(evidence.source.model_dump(mode="json"), ensure_ascii=False)
                    if evidence.source else None,
                    evidence.retrieved_at,
                    json.dumps(evidence.supporting_evidence, ensure_ascii=False),
                    json.dumps(evidence.contradictory_evidence, ensure_ascii=False),
                    evidence.confidence,
                    evidence.freshness,
                    evidence.verification_status,
                    hashlib.sha256(evidence.statement.encode("utf-8")).hexdigest(),
                ),
            )
        if report.signal_accountability:
            signal = report.signal_accountability
            connection.execute(
                """
                INSERT INTO prediction_history
                    (task_id, user_id, symbol, signal, signal_date, baseline_price,
                     horizon_sessions, snapshot_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_id, symbol) DO NOTHING
                """,
                (
                    task_id,
                    user_id,
                    report.symbol,
                    signal.signal,
                    signal.signal_date,
                    signal.baseline_price,
                    signal.horizon_sessions,
                    json.dumps(signal.model_dump(mode="json"), ensure_ascii=False),
                ),
            )
        for event in build_timeline_events(report):
            connection.execute(
                """
                INSERT INTO company_timeline_events
                    (task_id, symbol, event_date, event_type, title, summary, evidence_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (task_id, event_type, event_date, title) DO NOTHING
                """,
                (
                    task_id,
                    report.symbol,
                    event["event_date"],
                    event["event_type"],
                    event["title"],
                    event["summary"],
                    json.dumps(event["evidence"], ensure_ascii=False),
                ),
            )
        connection.execute(
            "UPDATE research_tasks SET status = 'completed', completed_at = ? WHERE task_id = ?",
            (completed_at, task_id),
        )
    return task_id


def persist_agent_failure(
    user_id: int,
    ticker: str,
    agent_name: str,
    error_message: str,
) -> int:
    completed_at = datetime.now(timezone.utc).isoformat()
    output = {
        "agent": agent_name,
        "symbol": ticker,
        "generated_at": completed_at,
        "status": "failed",
        "summary": "The agent could not complete its analysis.",
        "insights": [],
        "key_findings": [],
        "sources": [],
        "warnings": [],
        "error_message": error_message,
    }
    with get_connection() as connection:
        cursor = connection.execute(
            """
            INSERT INTO research_tasks
                (user_id, ticker, market, requested_period, status, completed_at)
            VALUES (?, ?, ?, ?, 'failed', ?)
            RETURNING task_id
            """,
            (user_id, ticker, "Unknown", "1y", completed_at),
        )
        task_id = cursor.fetchone()["task_id"]
        connection.execute(
            """
            INSERT INTO agent_results
                (task_id, agent_name, status, output_json, error_message)
            VALUES (?, ?, 'failed', ?, ?)
            """,
            (
                task_id,
                agent_name,
                json.dumps(output, ensure_ascii=False, allow_nan=False),
                error_message,
            ),
        )
    return task_id


def persist_research_report(task_id: int, report: ResearchReport) -> None:
    payload = report.model_dump(mode="json")
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO research_reports (task_id, report_content, summary, limitations)
            VALUES (?, ?, ?, ?)
            """,
            (
                task_id,
                json.dumps(payload, ensure_ascii=False, allow_nan=False),
                report.executive_summary,
                json.dumps(report.limitations, ensure_ascii=False, allow_nan=False),
            ),
        )


def get_research_history(user_id: int, limit: int = 10) -> list[ResearchHistoryItem]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT tasks.task_id, tasks.ticker, tasks.market, tasks.status,
                   COALESCE(reports.summary, failures.error_message, '') AS summary,
                   COALESCE(reports.created_at, tasks.completed_at, tasks.created_at)
                       AS generated_at
            FROM research_tasks AS tasks
            LEFT JOIN research_reports AS reports ON reports.task_id = tasks.task_id
            LEFT JOIN (
                SELECT task_id, MIN(error_message) AS error_message
                FROM agent_results
                WHERE status = 'failed'
                GROUP BY task_id
            ) AS failures ON failures.task_id = tasks.task_id
            WHERE tasks.user_id = ?
            ORDER BY COALESCE(reports.created_at, tasks.completed_at, tasks.created_at)
                DESC, tasks.task_id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
    return [
        ResearchHistoryItem(
            task_id=row["task_id"],
            symbol=row["ticker"],
            market=row["market"],
            status=row["status"],
            summary=row["summary"],
            generated_at=str(row["generated_at"]),
        )
        for row in rows
    ]


def get_research_report(user_id: int, task_id: int) -> ResearchReport | None:
    with get_connection() as connection:
        row = connection.execute(
            """
            SELECT reports.report_content
            FROM research_reports AS reports
            JOIN research_tasks AS tasks ON tasks.task_id = reports.task_id
            WHERE tasks.user_id = ? AND tasks.task_id = ?
            ORDER BY reports.created_at DESC
            LIMIT 1
            """,
            (user_id, task_id),
        ).fetchone()
    if row is None:
        return None
    return ResearchReport.model_validate(json.loads(row["report_content"]))


def _saved_stock_symbol_column(connection: DatabaseConnection) -> str:
    if connection.is_postgres:
        rows = connection.execute(
            """
            SELECT column_name AS name
            FROM information_schema.columns
            WHERE table_schema = current_schema() AND table_name = 'saved_stocks'
            """
        ).fetchall()
    else:
        rows = connection.execute("PRAGMA table_info(saved_stocks)").fetchall()
    columns = {row["name"] for row in rows}
    if "symbol" in columns:
        return "symbol"
    if "ticker" in columns:
        return "ticker"
    raise RuntimeError("The saved_stocks table has no symbol or ticker column")


def get_saved_stocks(user_id: int) -> list[SavedStock]:
    with get_connection() as connection:
        symbol_column = _saved_stock_symbol_column(connection)
        rows = connection.execute(
            f"""
            SELECT {symbol_column} AS symbol, created_at
            FROM saved_stocks
            WHERE user_id = ?
            ORDER BY created_at DESC, {symbol_column}
            """,
            (user_id,),
        ).fetchall()
    return [
        SavedStock(symbol=row["symbol"], created_at=str(row["created_at"]))
        for row in rows
    ]


def save_stock(user_id: int, symbol: str) -> SavedStock:
    with get_connection() as connection:
        symbol_column = _saved_stock_symbol_column(connection)
        connection.execute(
            f"""
            INSERT INTO saved_stocks (user_id, {symbol_column}) VALUES (?, ?)
            ON CONFLICT (user_id, {symbol_column}) DO NOTHING
            """,
            (user_id, symbol),
        )
        row = connection.execute(
            f"""
            SELECT {symbol_column} AS symbol, created_at
            FROM saved_stocks
            WHERE user_id = ? AND {symbol_column} = ?
            """,
            (user_id, symbol),
        ).fetchone()
    return SavedStock(symbol=row["symbol"], created_at=str(row["created_at"]))


def remove_saved_stock(user_id: int, symbol: str) -> bool:
    with get_connection() as connection:
        symbol_column = _saved_stock_symbol_column(connection)
        cursor = connection.execute(
            f"DELETE FROM saved_stocks WHERE user_id = ? AND {symbol_column} = ?",
            (user_id, symbol),
        )
    return cursor.rowcount > 0


def save_simulation_scenario(
    user_id: int,
    symbol: str,
    scenario_name: str,
    baseline: dict,
    inputs: dict,
    output: dict,
) -> int:
    with get_connection() as connection:
        task = connection.execute(
            """
            SELECT task_id FROM research_tasks
            WHERE user_id = ? AND ticker = ? AND status = 'completed'
            ORDER BY task_id DESC LIMIT 1
            """,
            (user_id, symbol),
        ).fetchone()
        cursor = connection.execute(
            """
            INSERT INTO simulation_scenarios
                (user_id, task_id, symbol, scenario_name, baseline_json, inputs_json, output_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            RETURNING scenario_id
            """,
            (
                user_id,
                task["task_id"] if task else None,
                symbol,
                scenario_name,
                json.dumps(baseline, ensure_ascii=False, allow_nan=False),
                json.dumps(inputs, ensure_ascii=False, allow_nan=False),
                json.dumps(output, ensure_ascii=False, allow_nan=False),
            ),
        )
        return cursor.fetchone()["scenario_id"]


def get_research_preferences(user_id: int):
    from .schemas import ResearchPreferences

    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM user_research_preferences WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        symbol_column = _saved_stock_symbol_column(connection)
        stocks = connection.execute(
            f"SELECT {symbol_column} AS symbol FROM saved_stocks "
            f"WHERE user_id = ? ORDER BY {symbol_column}",
            (user_id,),
        ).fetchall()
    if row is None:
        return ResearchPreferences(saved_stocks=[item["symbol"] for item in stocks])
    return ResearchPreferences(
        investment_horizon=row["investment_horizon"],
        risk_tolerance=row["risk_tolerance"],
        preferred_sectors=json.loads(row["preferred_sectors_json"]),
        saved_stocks=[item["symbol"] for item in stocks],
        research_preferences=json.loads(row["research_preferences_json"]),
    )


def save_research_preferences(user_id: int, preferences) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO user_research_preferences
                (user_id, investment_horizon, risk_tolerance, preferred_sectors_json,
                 saved_stocks_json, research_preferences_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT (user_id) DO UPDATE SET
                investment_horizon = excluded.investment_horizon,
                risk_tolerance = excluded.risk_tolerance,
                preferred_sectors_json = excluded.preferred_sectors_json,
                saved_stocks_json = excluded.saved_stocks_json,
                research_preferences_json = excluded.research_preferences_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (
                user_id,
                preferences.investment_horizon,
                preferences.risk_tolerance,
                json.dumps(preferences.preferred_sectors, ensure_ascii=False),
                json.dumps(preferences.saved_stocks, ensure_ascii=False),
                json.dumps(preferences.research_preferences, ensure_ascii=False),
            ),
        )
        symbol_column = _saved_stock_symbol_column(connection)
        connection.execute("DELETE FROM saved_stocks WHERE user_id = ?", (user_id,))
        for symbol in dict.fromkeys(preferences.saved_stocks):
            connection.execute(
                f"INSERT INTO saved_stocks (user_id, {symbol_column}) VALUES (?, ?)",
                (user_id, symbol),
            )


def get_user_anomalies(user_id: int, symbol: Optional[str] = None) -> list[dict]:
    statement = """
        SELECT anomaly_events.* FROM anomaly_events
        JOIN research_tasks ON research_tasks.task_id = anomaly_events.task_id
        WHERE research_tasks.user_id = ?
    """
    parameters: list[Any] = [user_id]
    if symbol:
        statement += " AND anomaly_events.symbol = ?"
        parameters.append(symbol)
    statement += " ORDER BY event_date DESC, anomaly_id DESC LIMIT 200"
    with get_connection() as connection:
        rows = connection.execute(statement, parameters).fetchall()
    return [
        {
            "symbol": row["symbol"],
            "event_date": row["event_date"],
            "anomaly_type": row["anomaly_type"],
            "severity": row["severity"],
            "observed_value": row["observed_value"],
            "expected_value": row["expected_value"],
            "z_score": row["z_score"],
            "explanation": row["explanation"],
            "related_news": json.loads(row["context_json"]),
        }
        for row in rows
    ]


def get_user_relationships(user_id: int, symbol: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT company_relationships.* FROM company_relationships
            JOIN research_tasks ON research_tasks.task_id = company_relationships.task_id
            WHERE research_tasks.user_id = ? AND source_symbol = ?
            ORDER BY company_relationships.created_at DESC
            """,
            (user_id, symbol),
        ).fetchall()
    return [
        {
            "source_symbol": row["source_symbol"],
            "target": row["target"],
            "relationship_type": row["relationship_type"],
            "confidence": row["confidence"],
            "evidence": json.loads(row["evidence_json"]),
            "explanation": row["explanation"],
        }
        for row in rows
    ]


def get_user_evidence(user_id: int, task_id: int) -> list[dict] | None:
    with get_connection() as connection:
        task = connection.execute(
            "SELECT 1 FROM research_tasks WHERE user_id = ? AND task_id = ?",
            (user_id, task_id),
        ).fetchone()
        if task is None:
            return None
        rows = connection.execute(
            "SELECT * FROM evidence_records WHERE task_id = ? ORDER BY evidence_id",
            (task_id,),
        ).fetchall()
    return [
        {
            "subject_type": row["subject_type"],
            "subject": row["subject"],
            "statement": row["statement"],
            "source": json.loads(row["source_json"]) if row["source_json"] else None,
            "retrieved_at": str(row["retrieved_at"]),
            "supporting_evidence": json.loads(row["supporting_json"]),
            "contradictory_evidence": json.loads(row["contradictory_json"]),
            "confidence": row["confidence"],
            "freshness": row["freshness"],
            "verification_status": row["verification_status"],
        }
        for row in rows
    ]


def get_user_timeline(user_id: int, symbol: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT company_timeline_events.* FROM company_timeline_events
            JOIN research_tasks ON research_tasks.task_id = company_timeline_events.task_id
            WHERE research_tasks.user_id = ? AND company_timeline_events.symbol = ?
            ORDER BY timeline_event_id
            """,
            (user_id, symbol),
        ).fetchall()
    deduplicated = {}
    for row in rows:
        key = (row["event_date"], row["event_type"], row["title"])
        deduplicated[key] = {
            "event_date": row["event_date"],
            "event_type": row["event_type"],
            "title": row["title"],
            "summary": row["summary"],
            "evidence": json.loads(row["evidence_json"]),
        }
    return sorted(deduplicated.values(), key=lambda event: event["event_date"])


def get_pending_predictions(user_id: int, symbol: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT prediction_history.* FROM prediction_history
            LEFT JOIN prediction_evaluations
                ON prediction_evaluations.prediction_id = prediction_history.prediction_id
            WHERE prediction_history.user_id = ? AND prediction_history.symbol = ?
                AND prediction_evaluations.prediction_id IS NULL
                AND prediction_history.signal IN ('Bullish', 'Bearish')
            ORDER BY prediction_history.created_at
            """,
            (user_id, symbol),
        ).fetchall()
    return [dict(row) for row in rows]


def save_prediction_evaluation(prediction_id: int, evaluation: dict) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO prediction_evaluations
                (prediction_id, actual_date, actual_price, actual_return, direction_correct)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT (prediction_id) DO NOTHING
            """,
            (
                prediction_id,
                evaluation["actual_date"],
                evaluation["actual_price"],
                evaluation["actual_return"],
                evaluation["direction_correct"],
            ),
        )


def get_user_predictions(user_id: int) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT prediction_history.*, prediction_evaluations.actual_date,
                   prediction_evaluations.actual_price, prediction_evaluations.actual_return,
                   prediction_evaluations.direction_correct, prediction_evaluations.evaluated_at
            FROM prediction_history
            LEFT JOIN prediction_evaluations
                ON prediction_evaluations.prediction_id = prediction_history.prediction_id
            WHERE prediction_history.user_id = ?
            ORDER BY prediction_history.created_at DESC
            LIMIT 200
            """,
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]


def get_user_scenarios(user_id: int, symbol: Optional[str] = None) -> list[dict]:
    statement = """
        SELECT scenario_id, symbol, scenario_name, baseline_json, inputs_json,
               output_json, created_at
        FROM simulation_scenarios
        WHERE user_id = ?
    """
    parameters: list[Any] = [user_id]
    if symbol:
        statement += " AND symbol = ?"
        parameters.append(symbol)
    statement += " ORDER BY created_at DESC LIMIT 100"
    with get_connection() as connection:
        rows = connection.execute(statement, parameters).fetchall()
    return [
        {
            "scenario_id": row["scenario_id"],
            "symbol": row["symbol"],
            "name": row["scenario_name"],
            "baseline": json.loads(row["baseline_json"]),
            "inputs": json.loads(row["inputs_json"]),
            "output": json.loads(row["output_json"]),
            "created_at": str(row["created_at"]),
        }
        for row in rows
    ]
