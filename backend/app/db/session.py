import os
from pathlib import Path
from typing import Any, Dict, Generator, Optional
from urllib.parse import urlparse
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, declarative_base
from backend.app.core.config import settings
from backend.app.core.logging import logger

Base = declarative_base()

# Fail-safe guard: prevent automated tests from writing outside dedicated *_test databases
_is_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST")) or settings.TESTING
if _is_pytest:
    _parsed_db = urlparse(settings.DATABASE_URL.replace("postgresql+psycopg2://", "postgresql://"))
    _db_name = (_parsed_db.path or "").lstrip("/")
    if not _db_name or not _db_name.endswith("_test"):
        raise RuntimeError(
            "FAIL-SAFE ABORT: Automated tests must strictly target an isolated '*_test' database "
            f"(got '{_db_name or 'unknown'}'). Configure TESTING=1 with 'stock_analyst_test' via conftest.py."
        )

try:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False
    )
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
except Exception as e:
    logger.error(f"Failed to initialize database engine: {type(e).__name__}")
    engine = None
    SessionLocal = None


def get_db() -> Generator:
    """FastAPI database session dependency."""
    if SessionLocal is None:
        raise RuntimeError("Database engine is not configured or failed to initialize.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection() -> dict:
    """Verifies persistent database connectivity and returns status metadata."""
    if engine is None:
        return {"connected": False, "error": "Engine not initialized", "dialect": "unknown"}
    try:
        with engine.connect() as conn:
            result = conn.execute(text("SELECT 1")).scalar()
            version = conn.execute(text("SELECT version()")).scalar()
            return {
                "connected": result == 1,
                "dialect": engine.dialect.name,
                "version": str(version)[:60] if version else "N/A"
            }
    except Exception as e:
        logger.warning(f"Database connectivity check failed: {type(e).__name__}")
        return {
            "connected": False,
            "error": f"Database connection failed ({type(e).__name__})",
            "dialect": getattr(engine, "dialect", None).name if engine and hasattr(engine, "dialect") else "unknown"
        }


def get_alembic_head_revision() -> str:
    """Reads the authoritative Alembic head revision from backend/alembic.ini."""
    backend_dir = Path(__file__).resolve().parent.parent.parent
    ini_path = backend_dir / "alembic.ini"
    cfg = Config(str(ini_path))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    if len(heads) != 1:
        raise RuntimeError(f"Expected single Alembic head revision, found: {heads}")
    return heads[0]


def verify_database_schema(
    target_engine=None,
    expected_head: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Non-destructively verifies database connectivity, Alembic revision head parity,
    and presence of all required ORM tables without executing DDL or stamping.
    """
    eng = target_engine or engine
    if eng is None:
        return {
            "compatible": False,
            "connected": False,
            "status_code": "DB_UNAVAILABLE",
            "expected_revision": expected_head,
            "actual_revision": None,
            "missing_tables": [],
            "reason": "Database engine is not initialized.",
        }

    try:
        expected = expected_head or get_alembic_head_revision()
    except Exception as exc:
        return {
            "compatible": False,
            "connected": False,
            "status_code": "ALEMBIC_CONFIG_ERROR",
            "expected_revision": expected_head,
            "actual_revision": None,
            "missing_tables": [],
            "reason": f"Failed to resolve Alembic head revision ({type(exc).__name__}).",
        }

    try:
        with eng.connect() as conn:
            conn.execute(text("SELECT 1")).scalar()
            insp = inspect(conn)
            existing_tables = set(insp.get_table_names(schema="public") or insp.get_table_names())
            if "alembic_version" not in existing_tables:
                return {
                    "compatible": False,
                    "connected": True,
                    "status_code": "SCHEMA_UNINITIALIZED",
                    "expected_revision": expected,
                    "actual_revision": None,
                    "missing_tables": sorted(existing_tables),
                    "reason": "Alembic version table missing. Run 'alembic upgrade head' before starting service.",
                }
            revs = conn.execute(text("SELECT version_num FROM alembic_version")).scalars().all()
            if len(revs) != 1:
                return {
                    "compatible": False,
                    "connected": True,
                    "status_code": "UNEXPECTED_REVISION",
                    "expected_revision": expected,
                    "actual_revision": ",".join(revs) if revs else None,
                    "missing_tables": [],
                    "reason": f"Unexpected alembic_version row state ({revs}).",
                }
            actual_rev = revs[0]
            if actual_rev != expected:
                return {
                    "compatible": False,
                    "connected": True,
                    "status_code": "REVISION_MISMATCH",
                    "expected_revision": expected,
                    "actual_revision": actual_rev,
                    "missing_tables": [],
                    "reason": f"Database revision '{actual_rev}' does not match expected head '{expected}'. Run 'alembic upgrade head'.",
                }

            from backend.app.db import models  # noqa: F401
            required_tables = set(Base.metadata.tables.keys())
            missing = sorted(required_tables - existing_tables)
            if missing:
                return {
                    "compatible": False,
                    "connected": True,
                    "status_code": "MISSING_REQUIRED_TABLES",
                    "expected_revision": expected,
                    "actual_revision": actual_rev,
                    "missing_tables": missing,
                    "reason": f"Required tables missing despite matching Alembic revision: {', '.join(missing)}.",
                }

            return {
                "compatible": True,
                "connected": True,
                "status_code": "OK",
                "expected_revision": expected,
                "actual_revision": actual_rev,
                "missing_tables": [],
                "reason": "Schema revision and required tables verified.",
            }
    except Exception as exc:
        logger.warning(f"Schema verification failed: {type(exc).__name__}")
        return {
            "compatible": False,
            "connected": False,
            "status_code": "DB_UNAVAILABLE",
            "expected_revision": expected,
            "actual_revision": None,
            "missing_tables": [],
            "reason": f"Database connection or schema check failed ({type(exc).__name__}).",
        }


def init_db(allow_create_all: bool = False) -> None:
    """
    Disabled by default for persistent environments (W1-DB-01): Alembic is the sole schema migration authority.
    Explicit DDL is permitted ONLY when allow_create_all=True against an isolated '*_test' database.
    """
    if engine is None:
        logger.error("Cannot initialize tables: Engine is None.")
        return

    parsed = urlparse(str(engine.url).replace("postgresql+psycopg2://", "postgresql://"))
    db_name = (parsed.path or "").lstrip("/")
    if not allow_create_all:
        raise RuntimeError(
            "Implicit schema creation (init_db / Base.metadata.create_all) is disabled. "
            "Run Alembic migrations ('alembic upgrade head') instead."
        )
    if not db_name.endswith("_test"):
        raise RuntimeError(
            f"Refusing implicit DDL on non-test database '{db_name}'. Run Alembic migrations explicitly."
        )

    from backend.app.db import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    logger.info("Isolated test database tables initialized explicitly.")
