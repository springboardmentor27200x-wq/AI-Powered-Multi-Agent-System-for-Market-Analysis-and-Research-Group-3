import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
import mongomock

from app.database import get_db
from app.deps import get_market_service
from app.main import app
from app.models import ensure_indexes
from app.services.market_data import (
    MarketDataService, ProviderError, RawHistory, SearchHit, SymbolNotFoundError,
)


class FakeProvider:
    name = "Fake provider"

    def __init__(self):
        self.history_calls = 0

    def search(self, query, market):
        return [SearchHit("TCS.NS", "Tata Consultancy Services Ltd", "NSE", "EQUITY")] \
            if "tcs" in query.lower() else []

    def history(self, symbol, period, interval):
        self.history_calls += 1
        if symbol == "NOPE.NS":
            raise SymbolNotFoundError("No price data found for 'NOPE.NS'.")
        if symbol == "DOWN.NS":
            raise ProviderError("upstream timeout")
        idx = pd.bdate_range("2024-01-01", periods=30)
        close = np.linspace(100, 130, 30)
        df = pd.DataFrame({"Open": close - 0.5, "High": close + 1, "Low": close - 1,
                           "Close": close, "Volume": np.full(30, 5000.0)}, index=idx)
        return RawHistory(df, "INR", f"https://example.test/{symbol}")

    def profile(self, symbol):
        if symbol == "NOPE.NS":
            raise SymbolNotFoundError("No company profile found.")
        return {"symbol": symbol, "name": "Test Co", "sector": "Tech", "currency": "INR"}


@pytest.fixture
def provider():
    return FakeProvider()


@pytest.fixture
def client(provider):
    db = mongomock.MongoClient(tz_aware=True)["test_db"]  # in-memory MongoDB stand-in
    ensure_indexes(db)
    svc = MarketDataService(provider, cache_ttl=60)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_market_service] = lambda: svc
    # No `with` block: that would run the lifespan and try to reach a real MongoDB.
    yield TestClient(app)
    app.dependency_overrides.clear()


def register(client, email="a@example.com", password="correct-horse-1"):
    r = client.post("/api/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return register(client)
