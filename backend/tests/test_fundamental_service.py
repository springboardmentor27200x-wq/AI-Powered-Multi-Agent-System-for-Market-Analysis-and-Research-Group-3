from unittest.mock import patch
import pandas as pd

from app.services.fundamental_service import (
    get_fundamental_data
)


def test_fundamental_service():
    income = pd.DataFrame(
        {
            "2025": [
                2000000,
                800000,
                300000,
                100000
            ]
        },
        index=[
            "Total Revenue",
            "Gross Profit",
            "Operating Income",
            "Net Income"
        ]
    )

    balance = pd.DataFrame(
        {
            "2025": [
                500000,
                200000
            ]
        },
        index=[
            "Stockholders Equity",
            "Total Debt"
        ]
    )

    mock_stock = type(
        "MockStock",
        (),
        {
            "info": {
                "marketCap": 1000000,
                "longName": "Demo Company",
                "currency": "INR"
            },
            "financials": income,
            "balance_sheet": balance
        }
    )()

    with patch(
        "app.services.fundamental_service.yf.Ticker",
        return_value=mock_stock
    ):
        result = get_fundamental_data("DEMO.NS")

    assert result["ticker"] == "DEMO.NS"
    assert result["company_name"] == "Demo Company"
    assert result["ratios"]["pe_ratio"] == 10.0
    assert result["ratios"]["pb_ratio"] == 2.0
    assert result["ratios"]["roe_percent"] == 20.0
    assert result["data_quality"]["complete"] is True


def test_missing_financial_statements():
    mock_stock = type(
        "MockStock",
        (),
        {
            "info": {},
            "financials": pd.DataFrame(),
            "balance_sheet": pd.DataFrame()
        }
    )()

    with patch(
        "app.services.fundamental_service.yf.Ticker",
        return_value=mock_stock
    ):
        result = get_fundamental_data("DEMO.NS")

    assert result["ratios"]["pe_ratio"] is None
    assert result["data_quality"]["complete"] is False


def test_statement_value():
    from app.services.fundamental_service import get_statement_value

    statement = pd.DataFrame(
        {"2025": [5000]},
        index=["Total Revenue"]
    )

    assert get_statement_value(
        statement,
        ["Total Revenue"]
    ) == 5000.0


