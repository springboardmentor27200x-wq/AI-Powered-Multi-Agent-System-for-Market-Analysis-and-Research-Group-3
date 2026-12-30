import numpy as np
import pandas as pd


def make_prices(n=300, seed=7, drift=0.0005, vol=0.015, start=100.0) -> pd.Series:
    """Deterministic synthetic geometric random walk on business days."""
    rng = np.random.default_rng(seed)
    rets = rng.normal(drift, vol, n)
    prices = start * np.exp(np.cumsum(rets))
    return pd.Series(prices, index=pd.bdate_range("2023-01-02", periods=n), name="close")


def make_ohlcv(close: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({
        "open": close.shift(1).fillna(close.iloc[0]),
        "high": close * 1.01,
        "low": close * 0.99,
        "close": close,
        "volume": 1_000_000,
    }, index=close.index)
