from unittest.mock import patch

from app.agents.fundamental_agent import (
    generate_fundamental_analysis
)


def test_fundamental_agent():
    sample_data = {
        "ticker": "DEMO.NS",
        "company_name": "Demo Company",
        "currency": "INR",
        "financial_data": {},
        "ratios": {
            "pe_ratio": 10.0,
            "pb_ratio": 2.0,
            "roe_percent": 20.0,
            "debt_to_equity_percent": 40.0,
            "net_profit_margin_percent": 10.0
        },
        "data_quality": {
            "available_fields": [],
            "missing_fields": [],
            "complete": True
        },
        "source": "Yahoo Finance",
        "limitations": []
    }

    with patch(
        "app.agents.fundamental_agent.get_fundamental_data",
        return_value=sample_data
    ):
        result = generate_fundamental_analysis("DEMO.NS")

    assert result["status"] == "completed"
    assert result["ticker"] == "DEMO.NS"
    assert result["agent_name"] == "Fundamental Analysis Agent"
    assert len(result["observations"]) >= 5


def test_agent_handles_missing_ratios():
    sample_data = {
        "ticker": "DEMO.NS",
        "company_name": "Demo Company",
        "currency": None,
        "financial_data": {},
        "ratios": {
            "pe_ratio": None,
            "pb_ratio": None,
            "roe_percent": None,
            "debt_to_equity_percent": None,
            "net_profit_margin_percent": None
        },
        "data_quality": {
            "available_fields": [],
            "missing_fields": ["revenue", "net_income"],
            "complete": False
        },
        "source": "Yahoo Finance",
        "limitations": []
    }

    with patch(
        "app.agents.fundamental_agent.get_fundamental_data",
        return_value=sample_data
    ):
        result = generate_fundamental_analysis("DEMO.NS")

    assert result["status"] == "completed"
    assert any(
        "unavailable" in item.lower() or "missing data" in item.lower()
        for item in result["observations"]
    )
