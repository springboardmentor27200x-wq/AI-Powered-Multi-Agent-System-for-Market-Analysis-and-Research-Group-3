
import pytest

from app.analysis.financial_ratios import (
    calculate_financial_ratios,
    safe_divide
)


def test_financial_ratios():
    data = {
        "market_cap": 1000000,
        "net_income": 100000,
        "total_equity": 500000,
        "total_debt": 200000,
        "revenue": 2000000,
        "gross_profit": 800000,
        "operating_income": 300000
    }

    result = calculate_financial_ratios(data)

    assert result["pe_ratio"] == 10.0
    assert result["pb_ratio"] == 2.0
    assert result["roe_percent"] == 20.0
    assert result["debt_to_equity_percent"] == 40.0
    assert result["net_profit_margin_percent"] == 5.0
    assert result["gross_profit_margin_percent"] == 40.0
    assert result["operating_profit_margin_percent"] == 15.0


def test_missing_financial_data():
    result = calculate_financial_ratios({})

    for value in result.values():
        assert value is None


def test_zero_denominator():
    assert safe_divide(100, 0) is None


def test_negative_net_income():
    data = {
        "market_cap": 1000000,
        "net_income": -50000
    }

    result = calculate_financial_ratios(data)

    assert result["pe_ratio"] == -20.0


def test_invalid_input():
    assert safe_divide("invalid", 100) is None


def test_missing_equity():
    data = {
        "market_cap": 1000000,
        "net_income": 100000,
        "total_equity": None
    }

    result = calculate_financial_ratios(data)

    assert result["pb_ratio"] is None
    assert result["roe_percent"] is None


# Independent financial ratio validation
def test_financial_ratios_independent_calculation():

    data = {
        "market_cap": 1000000,
        "net_income": 100000,
        "total_equity": 500000,
        "total_debt": 200000,
        "revenue": 2000000,
        "gross_profit": 800000,
        "operating_income": 300000
    }

    result = calculate_financial_ratios(data)

    expected = {
        "pe_ratio": 1000000 / 100000,
        "pb_ratio": 1000000 / 500000,
        "roe_percent": (100000 / 500000) * 100,
        "debt_to_equity_percent": (200000 / 500000) * 100,
        "net_profit_margin_percent": (100000 / 2000000) * 100,
        "gross_profit_margin_percent": (800000 / 2000000) * 100,
        "operating_profit_margin_percent": (300000 / 2000000) * 100
    }

    for ratio, expected_value in expected.items():
        assert result[ratio] == pytest.approx(expected_value)


if __name__ == "__main__":
    print("Financial ratio tests completed.")
