"""Fail-closed test database isolation guards and pre-import configuration helpers.

Standard-library + SQLAlchemy only. Never uses bare `assert` statements for safety gates.
Never falls back to operational DATABASE_URL or superuser credentials.
"""

import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Set, Tuple
from urllib.parse import urlparse

from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[2]
APPROVED_TEST_DATABASE = "stock_analyst_test"
APPROVED_DISPOSABLE_TEST_DBS: Set[str] = {"stock_analyst_test", "stock_analyst_w3_mig_test"}
FORBIDDEN_DATABASES: Set[str] = {"stock_analyst", "postgres", "template0", "template1"}
FORBIDDEN_TEST_ROLES: Set[str] = {"postgres", "equitylens_app", "equitylens_migrator"}
APPROVED_TEST_ROLES: Set[str] = {"equitylens_test"}
DEFAULT_LOCAL_HOSTS: Set[str] = {"127.0.0.1", "localhost"}
PRE_IMPORT_APP_MODULES: Tuple[str, ...] = (
    "backend.app.db.session",
    "backend.app.main",
)


def _truthy(val: Optional[str]) -> bool:
    return (val or "").strip().lower() in ("1", "true", "yes", "on")


def _normalize_pg_url_for_parse(raw_url: str) -> str:
    if not raw_url:
        return ""
    return raw_url.replace("postgresql+psycopg2://", "postgresql://", 1)


def _host_matches(actual_host: Optional[str], expected_host: str) -> bool:
    ah = (actual_host or "").strip().lower()
    eh = (expected_host or "").strip().lower()
    if ah == eh:
        return True
    if ah in DEFAULT_LOCAL_HOSTS and eh in DEFAULT_LOCAL_HOSTS:
        return True
    return False


def validate_test_url_components(
    raw_url: str,
    *,
    expected_db_name: str = APPROVED_TEST_DATABASE,
    expected_host: str = "127.0.0.1",
    expected_port: int = 5432,
    allowed_roles: Optional[Iterable[str]] = None,
    source_label: str = "EQUITYLENS_TEST_DATABASE_URL",
) -> Tuple[str, str, int, str]:
    """Parses a PostgreSQL URL cleanly and fails closed on db, host, port, or privileged/app role."""
    if not raw_url or not isinstance(raw_url, str):
        raise RuntimeError(f"Isolation error: {source_label} is missing or empty.")

    parsed = urlparse(_normalize_pg_url_for_parse(raw_url))
    if not parsed.scheme.startswith("postgres"):
        raise RuntimeError(f"Isolation error: {source_label} must target PostgreSQL, got scheme '{parsed.scheme}'.")

    db_name = parsed.path.lstrip("/")
    host = parsed.hostname or ""
    port = int(parsed.port or 5432)
    username = (parsed.username or "").strip()

    if not db_name:
        raise RuntimeError(f"Isolation error: {source_label} specifies no database name.")
    if db_name in FORBIDDEN_DATABASES:
        raise RuntimeError(f"Isolation error: {source_label} targets protected database '{db_name}'.")
    if expected_db_name not in APPROVED_DISPOSABLE_TEST_DBS:
        raise RuntimeError(f"Isolation error: '{expected_db_name}' is not an approved test database.")
    if db_name != expected_db_name:
        raise RuntimeError(
            f"Isolation error: {source_label} database '{db_name}' does not match approved target '{expected_db_name}'."
        )
    if not _host_matches(host, expected_host):
        raise RuntimeError(
            f"Isolation error: {source_label} host '{host}' does not match expected '{expected_host}'."
        )
    if port != int(expected_port):
        raise RuntimeError(
            f"Isolation error: {source_label} port {port} does not match expected {expected_port}."
        )
    if not username:
        raise RuntimeError(f"Isolation error: {source_label} specifies no database role.")
    if username in FORBIDDEN_TEST_ROLES:
        raise RuntimeError(
            f"Isolation error: {source_label} uses forbidden superuser/operational role '{username}'."
        )
    eff_roles = set(allowed_roles) if allowed_roles is not None else APPROVED_TEST_ROLES
    if username not in eff_roles:
        raise RuntimeError(
            f"Isolation error: {source_label} role '{username}' is not in approved test roles."
        )
    return db_name, host, port, username


def configure_isolated_test_env(
    *,
    explicit_test_db_url: Optional[str] = None,
    expected_db_name: str = APPROVED_TEST_DATABASE,
    expected_host: str = "127.0.0.1",
    expected_port: int = 5432,
    enforce_import_order: bool = True,
) -> str:
    """Requires explicit EQUITYLENS_TEST_DATABASE_URL BEFORE importing engine/app modules."""
    if expected_db_name in FORBIDDEN_DATABASES or expected_db_name not in APPROVED_DISPOSABLE_TEST_DBS:
        raise RuntimeError(f"Isolation error: '{expected_db_name}' is not a valid isolated test target.")

    if enforce_import_order:
        already_loaded = [m for m in PRE_IMPORT_APP_MODULES if m in sys.modules]
        if already_loaded:
            cur_env_db = urlparse(_normalize_pg_url_for_parse(os.environ.get("DATABASE_URL", ""))).path.lstrip("/")
            if not (_truthy(os.environ.get("TESTING")) and cur_env_db == expected_db_name):
                raise RuntimeError(
                    "Unsafe initialization order: application database/main modules "
                    f"{already_loaded} were imported before isolated test configuration."
                )

    explicit = (explicit_test_db_url or os.environ.get("EQUITYLENS_TEST_DATABASE_URL") or "").strip()
    if not explicit:
        raise RuntimeError(
            "Missing explicit test configuration: EQUITYLENS_TEST_DATABASE_URL must be set "
            "(never falls back to operational DATABASE_URL or superuser postgres credentials)."
        )

    validate_test_url_components(
        explicit,
        expected_db_name=expected_db_name,
        expected_host=expected_host,
        expected_port=expected_port,
        source_label="EQUITYLENS_TEST_DATABASE_URL",
    )

    os.environ["TESTING"] = "1"
    os.environ["DATABASE_URL"] = explicit
    os.environ["SCHEDULER_ENABLED"] = "false"
    os.environ["EQUITYLENS_TEST_DB_CONFIGURED"] = "1"
    return explicit


def _resolve_allowed_roles(allowed_roles: Optional[Iterable[str]]) -> Set[str]:
    if allowed_roles is not None:
        return {r.strip() for r in allowed_roles if r and r.strip()}
    env_roles = (os.environ.get("EQUITYLENS_TEST_ALLOWED_ROLES") or "").strip()
    if env_roles:
        return {r.strip() for r in env_roles.split(",") if r.strip()}
    return set(APPROVED_TEST_ROLES)


def verify_destructive_test_target(
    conn: Any,
    target_engine: Any,
    settings_obj: Any,
    *,
    expected_db_name: str = APPROVED_TEST_DATABASE,
    expected_host: str = "127.0.0.1",
    expected_port: int = 5432,
    allowed_roles: Optional[Iterable[str]] = None,
    forbid_superuser: bool = True,
) -> Dict[str, Any]:
    """Fail-closed gate executed on the exact live connection before destructive test SQL."""
    if not _truthy(os.environ.get("TESTING")):
        raise RuntimeError("Destructive test blocked: OS environment TESTING must be enabled.")
    if not bool(getattr(settings_obj, "TESTING", False)):
        raise RuntimeError("Destructive test blocked: settings.TESTING must be True.")

    eff_allowed_roles = _resolve_allowed_roles(allowed_roles)
    cfg_url = str(getattr(settings_obj, "DATABASE_URL", "") or "")
    cfg_db, cfg_host, cfg_port, cfg_role = validate_test_url_components(
        cfg_url,
        expected_db_name=expected_db_name,
        expected_host=expected_host,
        expected_port=expected_port,
        allowed_roles=eff_allowed_roles,
        source_label="settings.DATABASE_URL",
    )

    eng_url = getattr(target_engine, "url", None)
    if eng_url is None:
        raise RuntimeError("Destructive test blocked: SQLAlchemy engine URL is unavailable.")
    if isinstance(eng_url, str):
        eng_db, eng_host, eng_port, eng_role = validate_test_url_components(
            eng_url,
            expected_db_name=expected_db_name,
            expected_host=expected_host,
            expected_port=expected_port,
            allowed_roles=eff_allowed_roles,
            source_label="engine.url",
        )
    else:
        eng_db = str(getattr(eng_url, "database", "") or "")
        eng_host = str(getattr(eng_url, "host", "") or "")
        eng_port = int(getattr(eng_url, "port", None) or 5432)
        eng_role = str(getattr(eng_url, "username", "") or "")
        if not eng_db or eng_db in FORBIDDEN_DATABASES or eng_db != expected_db_name:
            raise RuntimeError(
                f"Destructive test blocked: engine.url database '{eng_db}' is not approved target '{expected_db_name}'."
            )
        if not _host_matches(eng_host, expected_host):
            raise RuntimeError(
                f"Destructive test blocked: engine.url host '{eng_host}' does not match '{expected_host}'."
            )
        if eng_port != int(expected_port):
            raise RuntimeError(
                f"Destructive test blocked: engine.url port {eng_port} does not match {expected_port}."
            )
        if not eng_role or eng_role in FORBIDDEN_TEST_ROLES or eng_role not in eff_allowed_roles:
            raise RuntimeError(
                f"Destructive test blocked: engine.url role '{eng_role}' is not authorized for isolated testing."
            )

    if cfg_db != eng_db or cfg_port != eng_port or cfg_role != eng_role or not _host_matches(cfg_host, eng_host):
        raise RuntimeError(
            "Destructive test blocked: mismatch between settings.DATABASE_URL and active SQLAlchemy engine.url."
        )

    row = conn.execute(
        text("SELECT current_database(), current_user, session_user, inet_server_port()")
    ).fetchone()
    if not row:
        raise RuntimeError("Destructive test blocked: live database identity query returned no row.")

    actual_db, actual_role, session_role, actual_port = row[0], row[1], row[2], row[3]
    if not actual_db or actual_db in FORBIDDEN_DATABASES or actual_db != expected_db_name:
        raise RuntimeError(
            f"Destructive test blocked: live connection current_database()='{actual_db}' != '{expected_db_name}'."
        )
    if actual_port is not None and int(actual_port) != int(expected_port):
        raise RuntimeError(
            f"Destructive test blocked: live server port {actual_port} != {expected_port}."
        )

    role_row = conn.execute(
        text("SELECT rolsuper FROM pg_roles WHERE rolname = :r"),
        {"r": actual_role},
    ).fetchone()
    is_super = bool(role_row[0]) if role_row else False

    if forbid_superuser and is_super:
        raise RuntimeError(
            f"Destructive test blocked: role '{actual_role}' holds superuser privileges, which are forbidden."
        )
    if actual_role in FORBIDDEN_TEST_ROLES or actual_role not in eff_allowed_roles:
        raise RuntimeError(
            f"Destructive test blocked: effective role '{actual_role}' is not authorized for isolated testing."
        )

    return {
        "database": actual_db,
        "role": actual_role,
        "session_role": session_role,
        "port": actual_port,
        "is_superuser": is_super,
    }


def safe_reset_public_schema(
    target_engine: Any,
    settings_obj: Any,
    *,
    expected_db_name: str = APPROVED_TEST_DATABASE,
    expected_host: str = "127.0.0.1",
    expected_port: int = 5432,
    allowed_roles: Optional[Iterable[str]] = None,
    forbid_superuser: bool = True,
) -> Dict[str, Any]:
    """Verifies target identity on the same transaction before resetting public schema."""
    with target_engine.begin() as conn:
        identity = verify_destructive_test_target(
            conn,
            target_engine,
            settings_obj,
            expected_db_name=expected_db_name,
            expected_host=expected_host,
            expected_port=expected_port,
            allowed_roles=allowed_roles,
            forbid_superuser=forbid_superuser,
        )
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    return identity
