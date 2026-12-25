"""Automated test suite for Specialized Research Agents, Calculations, and Gemini Service."""

import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db import models
from backend.app.core.config import settings
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent


client = TestClient(app)


def test_gemini_service_offline_fallback(monkeypatch):
    """Verifies that an unconfigured Gemini service falls back safely without unhandled exceptions."""
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    unconfigured = GeminiService()

    fallback = {
        "status": "DETERMINISTIC",
        "value": 42
    }
    result = unconfigured.generate_json_interpretation(
        prompt="Test prompt",
        system_instruction="Test instruction",
        fallback_data=fallback
    )
    assert result["ai_available"] is False
    assert result["analysis_mode"] == "DETERMINISTIC_FALLBACK"
    assert result["status"] == "DETERMINISTIC"


def test_gemini_service_live_execution():
    """Verifies genuine live Gemini service execution with structured metadata."""
    if not gemini_service.is_configured:
        pytest.skip("Gemini API key is not configured in environment.")

    fallback = {"status": "FALLBACK"}
    result = gemini_service.generate_json_interpretation(
        prompt="Return valid JSON with key status='OK'",
        system_instruction="Return valid JSON only.",
        fallback_data=fallback
    )
    assert "ai_available" in result
    assert "analysis_mode" in result
    assert "model_name" in result
    assert "generated_at" in result


def test_independent_financial_ratio_calculations():
    """Independent numerical unit tests verifying exact financial ratio formulas."""
    # Mock annual statements
    annual_2026 = {
        "period_end": "2026-03-31",
        "total_revenue": 100000.0,
        "operating_income": 15000.0,
        "net_income": 10000.0,
        "gross_profit": 35000.0,
        "shareholders_equity": 50000.0,
        "total_assets": 120000.0,
        "total_debt": 25000.0,
        "current_assets": 40000.0,
        "current_liabilities": 20000.0,
        "eps": 50.0,
        "book_value_per_share": 250.0
    }
    annual_2025 = {
        "period_end": "2025-03-31",
        "total_revenue": 80000.0,
        "net_income": 8000.0,
        "shareholders_equity": 45000.0,
        "total_assets": 100000.0
    }

    current_price = 1000.0

    ratios, details = fundamental_agent._calculate_ratios(
        current_price=current_price,
        annuals=[annual_2026, annual_2025],
        quarterlies=[]
    )

    # 1. Operating Margin: 15,000 / 100,000 = 15.00%
    assert ratios["operating_margin"]["value"] == 15.0
    assert ratios["operating_margin"]["formatted"] == "15.0%"

    # 2. Net Profit Margin: 10,000 / 100,000 = 10.00%
    assert ratios["net_margin"]["value"] == 10.0
    assert ratios["net_margin"]["formatted"] == "10.0%"

    # 3. Gross Margin: 35,000 / 100,000 = 35.00%
    assert ratios["gross_margin"]["value"] == 35.0
    assert ratios["gross_margin"]["formatted"] == "35.0%"

    # 4. ROE using Average Equity: 10,000 / ((50,000 + 45,000) / 2) = 10,000 / 47,500 = 21.05%
    expected_roe = round((10000.0 / 47500.0) * 100, 2)
    assert ratios["roe"]["value"] == expected_roe
    assert "average shareholders' equity" in ratios["roe"]["method"]

    # 5. ROA using Average Assets: 10,000 / ((120,000 + 100,000) / 2) = 10,000 / 110,000 = 9.09%
    expected_roa = round((10000.0 / 110000.0) * 100, 2)
    assert ratios["roa"]["value"] == expected_roa
    assert "average total assets" in ratios["roa"]["method"]

    # 6. Debt-to-Equity: 25,000 / 50,000 = 0.50x
    assert ratios["debt_to_equity"]["value"] == 0.5
    assert ratios["debt_to_equity"]["formatted"] == "0.5x"

    # 7. Current Ratio: 40,000 / 20,000 = 2.00x
    assert ratios["current_ratio"]["value"] == 2.0
    assert ratios["current_ratio"]["formatted"] == "2.0x"

    # 8. Revenue Growth YoY: (100,000 - 80,000) / 80,000 = +25.00%
    assert ratios["revenue_growth_yoy"]["value"] == 25.0
    assert ratios["revenue_growth_yoy"]["formatted"] == "+25.0%"

    # 9. Net Income Growth YoY: (10,000 - 8,000) / 8,000 = +25.00%
    assert ratios["net_income_growth_yoy"]["value"] == 25.0
    assert ratios["net_income_growth_yoy"]["formatted"] == "+25.0%"

    # 10. P/E Ratio: 1,000 / 50 = 20.00x
    assert ratios["pe_ratio"]["value"] == 20.0
    assert ratios["pe_ratio"]["formatted"] == "20.0x"

    # 11. P/B Ratio: 1,000 / 250 = 4.00x
    assert ratios["pb_ratio"]["value"] == 4.0
    assert ratios["pb_ratio"]["formatted"] == "4.0x"


def test_financial_calculations_missing_fields_and_zero_handling():
    """Verifies that missing data or zero denominators return explicit reasons instead of crashing."""
    incomplete_statement = {
        "period_end": "2026-03-31",
        "total_revenue": 0.0,  # Zero revenue
        "operating_income": 500.0,
        "shareholders_equity": None,
        "current_liabilities": 0.0  # Zero liabilities
    }

    ratios, details = fundamental_agent._calculate_ratios(
        current_price=None,
        annuals=[incomplete_statement],
        quarterlies=[]
    )

    assert ratios["operating_margin"]["value"] is None
    assert ratios["operating_margin"]["unavailable_reason"] is not None
    assert ratios["current_ratio"]["value"] is None
    assert ratios["pe_ratio"]["value"] is None
    assert ratios["pe_ratio"]["unavailable_reason"] is not None


def test_agents_api_endpoints(auth_client):
    """Tests all four research agent endpoints and research history against isolated test database records."""
    db = SessionLocal()
    try:
        stock = db.query(models.Stock).first()
        assert stock is not None, "At least one verified stock record must exist in DB."

        # 1. Fundamental Agent
        resp_fund = auth_client.get(f"/api/v1/agents/fundamental/{stock.id}")
        assert resp_fund.status_code == 200
        data_fund = resp_fund.json()
        assert "stock" in data_fund
        assert "computed_ratios" in data_fund
        assert "interpretation" in data_fund
        assert "summary" in data_fund["interpretation"]
        assert "key_findings" in data_fund["interpretation"]

        # 2. Technical Agent
        resp_tech = auth_client.get(f"/api/v1/agents/technical/{stock.id}")
        assert resp_tech.status_code == 200
        data_tech = resp_tech.json()
        assert "latest_indicators" in data_tech
        assert "conditions" in data_tech
        assert "interpretation" in data_tech
        assert "summary" in data_tech["interpretation"]

        # 3. News & Sentiment Agent
        resp_news = auth_client.get(f"/api/v1/agents/news-sentiment/{stock.id}")
        assert resp_news.status_code == 200
        data_news = resp_news.json()
        assert "sentiment_analysis" in data_news
        assert "overall_sentiment" in data_news["sentiment_analysis"]
        assert "summary" in data_news["sentiment_analysis"]

        # 4. Risk Analysis Agent
        resp_risk = auth_client.get(f"/api/v1/agents/risk/{stock.id}")
        assert resp_risk.status_code == 200
        data_risk = resp_risk.json()
        assert "quantitative_risk" in data_risk
        assert "risk_report" in data_risk
        assert "risk_score" in data_risk["risk_report"]
        assert "summary" in data_risk["risk_report"]

        # 5. Research History API
        resp_hist = auth_client.get("/api/v1/agents/history")
        assert resp_hist.status_code == 200
        data_hist = resp_hist.json()
        assert "items" in data_hist
        assert data_hist["total_count"] >= 1

    finally:
        db.close()


def test_agent_invalid_stock(auth_client):
    """Verifies 404 for non-existent stock ID."""
    resp = auth_client.get("/api/v1/agents/fundamental/999999")
    assert resp.status_code == 404
