from pathlib import Path
import os

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import declarative_base, sessionmaker
from dotenv import load_dotenv

DB_DIR = Path(__file__).resolve().parents[1] / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


def normalize_database_url(url: str) -> str:
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


SQLALCHEMY_DATABASE_URL = normalize_database_url(
    os.getenv("DATABASE_URL", f"sqlite:///{DB_DIR / 'app.db'}")
)

engine_options = {}
if SQLALCHEMY_DATABASE_URL.startswith("sqlite"):
    engine_options["connect_args"] = {"check_same_thread": False}
engine = create_engine(SQLALCHEMY_DATABASE_URL, **engine_options)


def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


if engine.dialect.name == "sqlite":
    event.listen(engine, "connect", enable_sqlite_foreign_keys)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def create_db_and_tables():
    from app.db.models import User

    Base.metadata.create_all(bind=engine)
    if engine.dialect.name == "postgresql":
        _upgrade_agent_result_status_constraint()


def _upgrade_agent_result_status_constraint():
    """Expand the legacy PostgreSQL agent-result status check for partial outputs."""
    with engine.begin() as connection:
        definition = connection.execute(text(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'agent_results'::regclass AND conname = 'ck_agent_results_status'"
        )).scalar()
        if not definition or ("partial" in definition and "unavailable" in definition):
            return
        connection.exec_driver_sql(
            "ALTER TABLE agent_results DROP CONSTRAINT ck_agent_results_status"
        )
        connection.exec_driver_sql(
            "ALTER TABLE agent_results ADD CONSTRAINT ck_agent_results_status "
            "CHECK (status IN ('queued', 'running', 'completed', 'partial', 'unavailable', 'failed'))"
        )
