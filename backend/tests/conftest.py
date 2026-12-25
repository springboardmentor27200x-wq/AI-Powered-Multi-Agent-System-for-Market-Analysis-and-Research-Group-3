"""Shared test fixtures.

The suite is fully offline: provider mode is forced to ``recorded`` (committed
fixtures) and non-loopback sockets are blocked.
"""

import os
import socket
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from alembic import command

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def _configure_environment(db_path: Path) -> None:
    os.environ.update(
        {
            "DATABASE_URL": f"sqlite:///{db_path}",
            "PROVIDER_MODE": "recorded",
            "GEMINI_API_KEY": "",
            "MARKET_DATA_URL": "",
            "MARKET_DATA_TOKEN": "",
            "STALE_CHECK": "false",
            "JWT_SECRET": "test-secret-0123456789abcdef0123456789abcdef",
            "LOG_LEVEL": "WARNING",
            "ENVIRONMENT": "test",
        }
    )


@pytest.fixture(scope="session")
def app_settings(tmp_path_factory):
    db_path = tmp_path_factory.mktemp("db") / "test.db"
    _configure_environment(db_path)

    from app import db as db_module
    from app.config import get_settings

    get_settings.cache_clear()
    db_module.reset_engine()

    config = Config(str(BACKEND_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(config, "head")
    return get_settings()


@pytest.fixture(scope="session")
def app(app_settings):
    from app.main import create_app

    return create_app(app_settings)


def _truncate_all() -> None:
    from app.db import get_sessionmaker
    from app.models import Base

    with get_sessionmaker()() as session:
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(table.delete())
        session.commit()


@pytest.fixture(autouse=True)
def _isolate(app_settings) -> Iterator[None]:
    yield
    _truncate_all()


@pytest.fixture(autouse=True)
def _block_network(monkeypatch) -> None:
    original_connect = socket.socket.connect
    allowed = {"127.0.0.1", "::1", "localhost"}

    def guarded_connect(self, address, *args, **kwargs):
        host = address[0] if isinstance(address, tuple) else address
        if host not in allowed:
            raise RuntimeError(f"network access blocked in tests: {address}")
        return original_connect(self, address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket.socket, "connect_ex", guarded_connect, raising=False)


@pytest.fixture
def db_session(app_settings) -> Iterator[Session]:
    from app.db import get_sessionmaker

    session = get_sessionmaker()()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def seeded(db_session, app_settings):
    from app.cli import seed_instruments

    seed_instruments(db_session, app_settings.universe_path)
    return db_session


@pytest.fixture
def client(app) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def register(client: TestClient, email: str | None = None, password: str = "correcthorse1"):
    email = email or f"user-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": "Test User"},
    )
    assert response.status_code == 201, response.text
    return email, password, response.json()


@pytest.fixture
def auth_client(client: TestClient):
    register(client)
    return client


def instrument_id(db_session: Session, symbol: str, exchange: str = "NSE") -> int:
    from sqlalchemy import select

    from app.models import Instrument

    instrument = db_session.scalar(
        select(Instrument).where(
            Instrument.symbol == symbol, Instrument.exchange == exchange
        )
    )
    assert instrument is not None
    return instrument.id
