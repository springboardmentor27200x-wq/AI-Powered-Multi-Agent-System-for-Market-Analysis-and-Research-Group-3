"""Regression tests for fail-closed database test isolation guards (Phase 5B.2R)."""

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

from backend.app.core.config import settings
from backend.app.db.session import engine
from backend.tests.db_isolation import (
    APPROVED_TEST_DATABASE,
    configure_isolated_test_env,
    safe_reset_public_schema,
    verify_destructive_test_target,
)


class _MockConn:
    """Mock SQLAlchemy connection returning deterministic identity/role tuples."""

    def __init__(self, actual_db="stock_analyst_test", actual_role="equitylens_test", is_super=False, port=5432):
        self.actual_db = actual_db
        self.actual_role = actual_role
        self.is_super = is_super
        self.port = port
        self.executed_sql = []

    def execute(self, stmt, params=None):
        sql_txt = str(stmt)
        self.executed_sql.append(sql_txt)

        class _Res:
            def __init__(self, row):
                self._row = row

            def fetchone(self):
                return self._row

        if "current_database()" in sql_txt:
            return _Res((self.actual_db, self.actual_role, self.actual_role, self.port))
        if "FROM pg_roles" in sql_txt:
            return _Res((self.is_super,))
        return _Res(None)


class _MockEngine:
    def __init__(self, url_str: str, conn: _MockConn):
        self.url = make_url(url_str)
        self._conn = conn

    def begin(self):
        conn = self._conn

        class _Ctx:
            def __enter__(self_ctx):
                return conn

            def __exit__(self_ctx, exc_type, exc, tb):
                return False

        return _Ctx()


def _test_settings(**overrides):
    data = {
        "TESTING": True,
        "DATABASE_URL": f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def test_01_operational_engine_with_test_settings_fails_closed():
    conn = _MockConn(actual_db=APPROVED_TEST_DATABASE)
    bad_engine = _MockEngine("postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/stock_analyst", conn)
    with pytest.raises(RuntimeError, match="protected database|not approved target"):
        verify_destructive_test_target(conn, bad_engine, _test_settings())


def test_02_test_engine_with_operational_settings_fails_closed():
    conn = _MockConn(actual_db=APPROVED_TEST_DATABASE)
    good_engine = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", conn)
    bad_settings = _test_settings(DATABASE_URL="postgresql+psycopg2://equitylens_app:pw@127.0.0.1:5432/stock_analyst")
    with pytest.raises(RuntimeError, match="protected database"):
        verify_destructive_test_target(conn, good_engine, bad_settings)


def test_03_incorrect_import_order_fails_closed(monkeypatch):
    monkeypatch.setenv("TESTING", "0")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://postgres:pw@127.0.0.1:5432/stock_analyst")
    assert "backend.app.db.session" in sys.modules
    with pytest.raises(RuntimeError, match="Unsafe initialization order"):
        configure_isolated_test_env(enforce_import_order=True)


def test_04_testing_disabled_fails_closed(monkeypatch):
    conn = _MockConn()
    good_engine = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", conn)

    monkeypatch.setenv("TESTING", "0")
    with pytest.raises(RuntimeError, match="OS environment TESTING"):
        verify_destructive_test_target(conn, good_engine, _test_settings(TESTING=True))

    monkeypatch.setenv("TESTING", "1")
    with pytest.raises(RuntimeError, match="settings.TESTING"):
        verify_destructive_test_target(conn, good_engine, _test_settings(TESTING=False))


def test_05_incorrect_or_unapproved_suffix_database_name_fails_closed():
    conn = _MockConn(actual_db="unrelated_app_test")
    wrong_engine = _MockEngine("postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/unrelated_app_test", conn)
    wrong_settings = _test_settings(DATABASE_URL="postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/unrelated_app_test")
    with pytest.raises(RuntimeError, match="does not match approved target"):
        verify_destructive_test_target(conn, wrong_engine, wrong_settings)


def test_06_incorrect_host_or_port_fails_closed():
    conn = _MockConn(port=5433)
    bad_host_eng = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@prod-db.internal:5432/{APPROVED_TEST_DATABASE}", conn)
    bad_host_cfg = _test_settings(DATABASE_URL=f"postgresql+psycopg2://equitylens_test:pw@prod-db.internal:5432/{APPROVED_TEST_DATABASE}")
    with pytest.raises(RuntimeError, match="host"):
        verify_destructive_test_target(conn, bad_host_eng, bad_host_cfg)

    bad_port_eng = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5433/{APPROVED_TEST_DATABASE}", conn)
    bad_port_cfg = _test_settings(DATABASE_URL=f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5433/{APPROVED_TEST_DATABASE}")
    with pytest.raises(RuntimeError, match="port"):
        verify_destructive_test_target(conn, bad_port_eng, bad_port_cfg)


def test_07_unexpected_live_connected_database_fails_closed():
    # URL strings say stock_analyst_test, but live connection reports stock_analyst
    spoofed_conn = _MockConn(actual_db="stock_analyst")
    mock_eng = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", spoofed_conn)
    with pytest.raises(RuntimeError, match="current_database\\(\\)='stock_analyst'"):
        safe_reset_public_schema(mock_eng, _test_settings())
    assert not any("DROP SCHEMA" in q for q in spoofed_conn.executed_sql)


def test_08_unexpected_or_superuser_role_fails_closed():
    # 1. Live connection reporting rolsuper=True blocked even if URL username passes initial filter
    super_conn = _MockConn(actual_role="equitylens_test", is_super=True)
    mock_eng = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", super_conn)
    with pytest.raises(RuntimeError, match="superuser privileges"):
        verify_destructive_test_target(
            super_conn, mock_eng, _test_settings(), allowed_roles=("equitylens_test",), forbid_superuser=True
        )

    # 2. Privileged postgres role in engine.url blocked immediately
    pg_eng = _MockEngine(f"postgresql+psycopg2://postgres:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", _MockConn())
    with pytest.raises(RuntimeError, match="not authorized"):
        verify_destructive_test_target(
            _MockConn(), pg_eng, _test_settings(), allowed_roles=("equitylens_test",), forbid_superuser=True
        )

    # 3. Unexpected non-test role returned by live connection blocked
    wrong_role_conn = _MockConn(actual_role="equitylens_app", is_super=False)
    with pytest.raises(RuntimeError, match="not authorized for isolated testing"):
        verify_destructive_test_target(
            wrong_role_conn, mock_eng, _test_settings(), allowed_roles=("equitylens_test",), forbid_superuser=True
        )


def test_09_missing_explicit_test_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv("EQUITYLENS_TEST_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg2://equitylens_app:pw@127.0.0.1:5432/stock_analyst")

    with pytest.raises(RuntimeError, match="Missing explicit test configuration"):
        configure_isolated_test_env(enforce_import_order=False)

    with pytest.raises(RuntimeError, match="forbidden superuser/operational role"):
        configure_isolated_test_env(
            explicit_test_db_url=f"postgresql+psycopg2://postgres:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}",
            enforce_import_order=False,
        )


def test_10_valid_isolated_test_execution_succeeds():
    # Live non-destructive verification on active stock_analyst_test connection under equitylens_test role
    with engine.connect() as conn:
        info = verify_destructive_test_target(
            conn,
            engine,
            settings,
            expected_db_name=APPROVED_TEST_DATABASE,
            allowed_roles=("equitylens_test",),
            forbid_superuser=True,
        )
        assert info["database"] == APPROVED_TEST_DATABASE
        assert info["role"] == "equitylens_test"
        assert info["is_superuser"] is False

    # Controlled schema-reset flow against mocked isolated connection with least-privilege role
    ok_conn = _MockConn(actual_db=APPROVED_TEST_DATABASE, actual_role="equitylens_test", is_super=False, port=5432)
    ok_eng = _MockEngine(f"postgresql+psycopg2://equitylens_test:pw@127.0.0.1:5432/{APPROVED_TEST_DATABASE}", ok_conn)
    res = safe_reset_public_schema(
        ok_eng,
        _test_settings(),
        expected_db_name=APPROVED_TEST_DATABASE,
        allowed_roles=("equitylens_test",),
        forbid_superuser=True,
    )
    assert res["database"] == APPROVED_TEST_DATABASE
    assert res["role"] == "equitylens_test"
    assert any("DROP SCHEMA public CASCADE" in q for q in ok_conn.executed_sql)
