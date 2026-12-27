import pandas as pd
import pytest

from app.services.stock_service import get_stock_history


def create_stock_data():
    return pd.DataFrame(
        {
            "Open": [100.0, 105.0, 110.0],
            "High": [110.0, 115.0, 120.0],
            "Low": [95.0, 100.0, 105.0],
            "Close": [105.0, 110.0, 115.0],
            "Volume": [1000, 1500, 2000]
        },
        index=pd.DatetimeIndex(
            ["2025-01-01", "2025-01-02", "2025-01-03"],
            name="Date"
        )
    )


def mock_history(monkeypatch, data):
    class MockTicker:
        def history(self, period):
            return data.copy()

    monkeypatch.setattr(
        "app.services.stock_service.yf.Ticker",
        lambda ticker: MockTicker()
    )


def test_valid_stock_data(monkeypatch):
    mock_history(monkeypatch, create_stock_data())
    result = get_stock_history("TEST.NS")

    assert len(result) == 3
    assert result["date"].iloc[0] == "2025-01-01"


def test_empty_stock_data(monkeypatch):
    mock_history(monkeypatch, pd.DataFrame())

    with pytest.raises(ValueError):
        get_stock_history("TEST.NS")


def test_missing_required_column(monkeypatch):
    data = create_stock_data().drop(columns=["Volume"])
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="Missing required column"):
        get_stock_history("TEST.NS")


def test_missing_values_are_removed(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "Close"] = None
    mock_history(monkeypatch, data)

    result = get_stock_history("TEST.NS")

    assert len(result) == 2
    assert not result["close"].isna().any()


def test_duplicate_records_are_removed(monkeypatch):
    data = create_stock_data()
    data = pd.concat([data, data.iloc[[0]]])
    mock_history(monkeypatch, data)

    result = get_stock_history("TEST.NS")

    assert len(result) == 3


def test_negative_price(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "Close"] = -10
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="Invalid stock prices"):
        get_stock_history("TEST.NS")


def test_negative_volume(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "Volume"] = -100
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="Trading volume"):
        get_stock_history("TEST.NS")


def test_high_lower_than_low(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "High"] = 90
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="High price"):
        get_stock_history("TEST.NS")


def test_open_outside_price_range(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "Open"] = 150
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="Open price"):
        get_stock_history("TEST.NS")


def test_close_outside_price_range(monkeypatch):
    data = create_stock_data()
    data.loc[data.index[0], "Close"] = 150
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="Close price"):
        get_stock_history("TEST.NS")


def test_all_invalid_records(monkeypatch):
    data = create_stock_data()
    data["Close"] = None
    mock_history(monkeypatch, data)

    with pytest.raises(ValueError, match="No valid stock records"):
        get_stock_history("TEST.NS")
def test_conflicting_duplicate_dates(monkeypatch):
    data = create_stock_data()
    duplicate = data.iloc[[0]].copy()
    duplicate["Close"] = 108.0

    data = pd.concat([data, duplicate])
    mock_history(monkeypatch, data)

    with pytest.raises(
        ValueError,
        match="Conflicting records found"
    ):
        get_stock_history("TEST.NS")