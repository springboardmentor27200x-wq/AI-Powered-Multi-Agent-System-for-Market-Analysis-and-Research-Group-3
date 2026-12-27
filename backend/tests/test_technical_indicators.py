
import pandas as pd
import pytest

from app.analysis.technical_indicators import (
    calculate_technical_indicators
)


def test_technical_indicators():
    # Generate 100 sample closing prices
    data = pd.DataFrame({
        "close": list(range(100, 200))
    })

    result = calculate_technical_indicators(data)

    required_columns = [
        "sma_20",
        "sma_50",
        "ema_12",
        "ema_26",
        "rsi_14",
        "macd",
        "macd_signal",
        "macd_histogram"
    ]

    # Check that all indicators are generated
    for column in required_columns:
        assert column in result.columns

    # Verify SMA calculation independently
    assert abs(result["sma_20"].iloc[19] - 109.5) < 0.0001

    # Verify RSI for continuously increasing prices
    assert abs(result["rsi_14"].iloc[-1] - 100) < 0.0001

    # Verify MACD relationship
    assert abs(
        result["macd_histogram"].iloc[-1] -
        (
            result["macd"].iloc[-1] -
            result["macd_signal"].iloc[-1]
        )
    ) < 0.0001

    print("All technical indicator tests passed!")


def test_empty_data():
    data = pd.DataFrame({"close": []})

    with pytest.raises(ValueError):
        calculate_technical_indicators(data)


def test_missing_close_column():
    data = pd.DataFrame({"open": [100, 101, 102]})

    with pytest.raises(ValueError):
        calculate_technical_indicators(data)


def test_independent_technical_indicator_calculations():

    # Create independent sample closing prices
    close = pd.Series(
        [100 + (i * 2) + (i % 5) for i in range(100)],
        dtype=float
    )

    data = pd.DataFrame({"close": close})

    result = calculate_technical_indicators(data)

    # Independently calculate expected SMA
    expected_sma_20 = close.rolling(window=20).mean()
    expected_sma_50 = close.rolling(window=50).mean()

    # Independently calculate expected EMA
    expected_ema_12 = close.ewm(
        span=12, adjust=False, min_periods=12
    ).mean()

    expected_ema_26 = close.ewm(
        span=26, adjust=False, min_periods=26
    ).mean()

    # Independently calculate expected RSI
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    avg_loss = loss.ewm(
        alpha=1/14, adjust=False, min_periods=14
    ).mean()

    rs = avg_gain / avg_loss
    expected_rsi = 100 - (100 / (1 + rs))

    expected_rsi = expected_rsi.mask(
        (avg_loss == 0) & (avg_gain > 0), 100
    )
    expected_rsi = expected_rsi.mask(
        (avg_loss == 0) & (avg_gain == 0), 50
    )

    # Independently calculate expected MACD
    expected_macd = expected_ema_12 - expected_ema_26

    expected_signal = expected_macd.ewm(
        span=9, adjust=False, min_periods=9
    ).mean()

    expected_histogram = expected_macd - expected_signal

    # Compare production results with independent calculations
    assert result["sma_20"].iloc[-1] == pytest.approx(
        expected_sma_20.iloc[-1]
    )

    assert result["sma_50"].iloc[-1] == pytest.approx(
        expected_sma_50.iloc[-1]
    )

    assert result["ema_12"].iloc[-1] == pytest.approx(
        expected_ema_12.iloc[-1]
    )

    assert result["ema_26"].iloc[-1] == pytest.approx(
        expected_ema_26.iloc[-1]
    )

    assert result["rsi_14"].iloc[-1] == pytest.approx(
        expected_rsi.iloc[-1]
    )

    assert result["macd"].iloc[-1] == pytest.approx(
        expected_macd.iloc[-1]
    )

    assert result["macd_signal"].iloc[-1] == pytest.approx(
        expected_signal.iloc[-1]
    )

    assert result["macd_histogram"].iloc[-1] == pytest.approx(
        expected_histogram.iloc[-1]
    )


