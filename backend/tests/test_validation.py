import pytest
import pandas as pd
import datetime
from backend.app.services.market_data_collector import MarketDataValidator


def test_validate_clean_dataframe_happy_path():
    data = {
        "date": [datetime.date(2024, 1, 1), datetime.date(2024, 1, 2)],
        "open": [100.0, 105.0],
        "high": [110.0, 112.0],
        "low": [98.0, 103.0],
        "close": [108.0, 111.0],
        "volume": [1000, 2000]
    }
    df = pd.DataFrame(data)
    clean_df, issues = MarketDataValidator.validate_and_clean_dataframe(df)
    assert len(clean_df) == 2
    assert len(issues) == 0


def test_validate_drops_duplicate_dates():
    data = {
        "date": [datetime.date(2024, 1, 1), datetime.date(2024, 1, 1)],
        "open": [100.0, 101.0],
        "high": [110.0, 111.0],
        "low": [98.0, 99.0],
        "close": [108.0, 109.0],
        "volume": [1000, 1500]
    }
    df = pd.DataFrame(data)
    clean_df, issues = MarketDataValidator.validate_and_clean_dataframe(df)
    assert len(clean_df) == 1
    assert any("duplicate date" in i for i in issues)


def test_validate_drops_nan_values():
    data = {
        "date": [datetime.date(2024, 1, 1), datetime.date(2024, 1, 2)],
        "open": [100.0, None],
        "high": [110.0, 112.0],
        "low": [98.0, 103.0],
        "close": [108.0, 111.0],
        "volume": [1000, 2000]
    }
    df = pd.DataFrame(data)
    clean_df, issues = MarketDataValidator.validate_and_clean_dataframe(df)
    assert len(clean_df) == 1
    assert any("NaN" in i for i in issues)


def test_validate_drops_inconsistent_ohlc():
    # Row 1: Valid
    # Row 2: High < Low (inconsistent)
    # Row 3: High < Open (inconsistent)
    # Row 4: Low > Close (inconsistent)
    data = {
        "date": [
            datetime.date(2024, 1, 1),
            datetime.date(2024, 1, 2),
            datetime.date(2024, 1, 3),
            datetime.date(2024, 1, 4)
        ],
        "open": [100.0, 100.0, 120.0, 100.0],
        "high": [110.0, 95.0, 110.0, 110.0],
        "low": [90.0, 105.0, 90.0, 105.0],
        "close": [105.0, 100.0, 105.0, 100.0],
        "volume": [1000, 1000, 1000, 1000]
    }
    df = pd.DataFrame(data)
    clean_df, issues = MarketDataValidator.validate_and_clean_dataframe(df)
    assert len(clean_df) == 1
    assert clean_df.iloc[0]["open"] == 100.0
    assert any("inconsistent OHLC" in i for i in issues)


def test_validate_drops_non_positive_prices():
    data = {
        "date": [datetime.date(2024, 1, 1), datetime.date(2024, 1, 2)],
        "open": [100.0, -5.0],
        "high": [110.0, 10.0],
        "low": [95.0, -10.0],
        "close": [105.0, 5.0],
        "volume": [1000, 500]
    }
    df = pd.DataFrame(data)
    clean_df, issues = MarketDataValidator.validate_and_clean_dataframe(df)
    assert len(clean_df) == 1
    assert any("non-positive prices" in i for i in issues)
