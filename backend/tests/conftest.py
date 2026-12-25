"""Pytest configuration ensuring fail-closed database isolation on stock_analyst_test."""

import datetime
from backend.tests.db_isolation import (
    APPROVED_TEST_DATABASE,
    configure_isolated_test_env,
    safe_reset_public_schema,
)

# Resolve and bind isolated test DB BEFORE importing settings/session/app
configure_isolated_test_env(expected_db_name=APPROVED_TEST_DATABASE)

import pytest
from fastapi.testclient import TestClient
from alembic import command
from alembic.config import Config

from backend.app.core.config import settings
from backend.app.main import app
from backend.app.db.session import engine, SessionLocal
from backend.app.db import models
from backend.app.services.auth_service import auth_service, rate_limiter


def _reset_and_seed_test_db():
    """Drops and recreates schema in verified stock_analyst_test cleanly via Alembic and seeds deterministic test data."""
    safe_reset_public_schema(engine, settings, expected_db_name=APPROVED_TEST_DATABASE)

    alembic_cfg = Config("backend/alembic.ini")
    command.upgrade(alembic_cfg, "head")

    db = SessionLocal()
    try:
        now = datetime.datetime.now(datetime.timezone.utc)

        # Seed stocks (RELIANCE, TCS)
        reliance = models.Stock(
            ticker="RELIANCE",
            name="Reliance Industries Limited",
            exchange="NSE",
            isin="INE002A01018",
            sector="Energy & Retail Conglomerate",
            industry="Oil & Gas Refining & Marketing",
            currency="INR",
            provider_symbol="RELIANCE.NS",
            bse_code="500325",
            created_at=now,
            updated_at=now
        )
        tcs = models.Stock(
            ticker="TCS",
            name="Tata Consultancy Services Limited",
            exchange="NSE",
            isin="INE467B01029",
            sector="Information Technology",
            industry="IT Services & Consulting",
            currency="INR",
            provider_symbol="TCS.NS",
            bse_code="532540",
            created_at=now,
            updated_at=now
        )
        db.add_all([reliance, tcs])
        db.commit()
        db.refresh(reliance)
        db.refresh(tcs)

        # Seed 30 days of synthetic deterministic OHLCV for technical & risk tests
        base_date = datetime.date(2026, 10, 1)
        for stock_obj, base_price in [(reliance, 1300.0), (tcs, 3150.0)]:
            for i in range(30):
                d = base_date + datetime.timedelta(days=i)
                close_p = base_price + (i * 2.5)
                db.add(models.MarketPrice(
                    stock_id=stock_obj.id,
                    date=d,
                    open=close_p - 5.0,
                    high=close_p + 10.0,
                    low=close_p - 8.0,
                    close=close_p,
                    adj_close=close_p,
                    volume=1000000 + i * 1000,
                    source="test_fixture",
                    retrieved_at=now
                ))

            # Seed annual metrics for 2 years
            for yr, rev, op_inc, net_inc, eq, assets, debt, ca, cl, eps, bvps in [
                (datetime.date(2026, 3, 31), 110000.0, 15000.0, 10000.0, 80000.0, 150000.0, 30000.0, 45000.0, 30000.0, 60.0, 600.0),
                (datetime.date(2025, 3, 31), 100000.0, 13000.0, 8500.0, 72000.0, 140000.0, 28000.0, 40000.0, 28000.0, 52.0, 540.0),
            ]:
                metrics_map = {
                    "total_revenue": rev,
                    "gross_profit": rev * 0.30,
                    "operating_income": op_inc,
                    "net_income": net_inc,
                    "shareholders_equity": eq,
                    "total_assets": assets,
                    "total_debt": debt,
                    "current_assets": ca,
                    "current_liabilities": cl,
                    "eps": eps,
                    "book_value_per_share": bvps,
                }
                for m_name, m_val in metrics_map.items():
                    db.add(models.FinancialMetric(
                        stock_id=stock_obj.id,
                        metric_name=m_name,
                        metric_value=m_val,
                        currency="INR",
                        unit="INR",
                        period_end=yr,
                        period_type="annual",
                        reporting_basis="consolidated",
                        source_name="test_fixture",
                        retrieved_at=now,
                        validation_status="VALID"
                    ))

            # Seed sample news
            db.add(models.FinancialNews(
                stock_id=stock_obj.id,
                headline=f"{stock_obj.name} reports quarterly operational expansion",
                publisher="Economic Times",
                url=f"https://example.com/news/{stock_obj.ticker.lower()}-1",
                canonical_url=f"https://example.com/news/{stock_obj.ticker.lower()}-1",
                content_hash=f"hash_{stock_obj.ticker}_1",
                published_at=now - datetime.timedelta(days=1),
                retrieved_at=now,
                source_type="FINANCIAL_JOURNALISM",
                source_name="Google News RSS",
                excerpt="Company reported growth across core operations."
            ))

            # Seed sample financial document so offline tests don't scrape live corporate PDFs
            db.add(models.FinancialDocument(
                stock_id=stock_obj.id,
                title=f"{stock_obj.name} Annual Report FY2025-26",
                document_type="Annual Report",
                publication_date=datetime.date(2026, 5, 1),
                fiscal_year="FY2025-26",
                source_url=f"https://example.com/ir/{stock_obj.ticker.lower()}-ar.pdf",
                source_name="Official IR Test Fixture",
                file_format="PDF",
                extraction_status="SUCCESS",
                extracted_summary="Audited financial results summary.",
                retrieved_at=now
            ))

        # Seed default normal test user & admin test user
        test_user = models.User(
            full_name="Test Analyst",
            email="analyst@test.local",
            password_hash=auth_service.hash_password("AnalystPassphrase2026!"),
            organization="Test Research",
            professional_role="Equity Analyst",
            role="USER",
            is_active=True,
            created_at=now,
            updated_at=now
        )
        test_admin = models.User(
            full_name="Platform Admin",
            email="admin@test.local",
            password_hash=auth_service.hash_password("AdminPassphrase2026!"),
            organization="EquityLens Ops",
            professional_role="System Administrator",
            role="ADMIN",
            is_active=True,
            created_at=now,
            updated_at=now
        )
        db.add_all([test_user, test_admin])
        db.commit()
    finally:
        db.close()


@pytest.fixture(scope="session", autouse=True)
def setup_isolated_test_database():
    _reset_and_seed_test_db()
    yield


@pytest.fixture(autouse=True)
def clear_rate_limiter_before_test():
    rate_limiter.reset_all()
    yield


@pytest.fixture
def anon_client():
    return TestClient(app, headers={"Origin": "http://testserver"})


@pytest.fixture
def auth_client():
    c = TestClient(app, headers={"Origin": "http://testserver"})
    res = c.post("/api/v1/auth/login", json={"email": "analyst@test.local", "password": "AnalystPassphrase2026!"})
    assert res.status_code == 200
    csrf = res.json()["csrf_token"]
    c.headers.update({"X-CSRF-Token": csrf})
    return c


@pytest.fixture
def admin_client():
    c = TestClient(app, headers={"Origin": "http://testserver"})
    res = c.post("/api/v1/auth/login", json={"email": "admin@test.local", "password": "AdminPassphrase2026!"})
    assert res.status_code == 200
    csrf = res.json()["csrf_token"]
    c.headers.update({"X-CSRF-Token": csrf})
    return c
