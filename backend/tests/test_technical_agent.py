from unittest.mock import patch
import pandas as pd

from app.agents.technical_agent import generate_technical_analysis


def create_sample_data():
    dates = pd.date_range(
        start="2025-01-01",
        periods=100,
        freq="B"
    )

    return pd.DataFrame({
        "date": dates,
        "open": [100 + i for i in range(100)],
        "high": [102 + i for i in range(100)],
        "low": [99 + i for i in range(100)],
        "close": [101 + i for i in range(100)],
        "volume": [10000] * 100
    })


def test_technical_agent():
    sample_data = create_sample_data()

    with patch(
        "app.agents.technical_agent.get_stock_history",
        return_value=sample_data
    ):
        result = generate_technical_analysis("DEMO.NS")

    assert result["status"] == "completed"
    assert result["ticker"] == "DEMO.NS"
    assert result["agent_name"] == "Technical Analysis Agent"
    assert result["records_analyzed"] == 100
    assert result["indicators"]["sma_20"] is not None
    assert len(result["observations"]) >= 3


def test_technical_agent_handles_empty_data():
    with patch(
        "app.agents.technical_agent.get_stock_history",
        return_value=pd.DataFrame()
    ):
        try:
            generate_technical_analysis("DEMO.NS")
            assert False, "Expected ValueError was not raised."
        except ValueError as error:
            assert "No historical stock data" in str(error)


def test_technical_agent_with_short_history():
    sample_data = create_sample_data().head(10)

    with patch(
        "app.agents.technical_agent.get_stock_history",
        return_value=sample_data
    ):
        result = generate_technical_analysis("DEMO.NS")

    assert result["status"] == "completed"
    assert result["indicators"]["sma_20"] is None
    assert any(
        "insufficient data" in item.lower()
        for item in result["observations"]
    )
