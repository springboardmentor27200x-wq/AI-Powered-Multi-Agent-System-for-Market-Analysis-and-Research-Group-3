"""Technical indicators and market-risk metrics (pure pandas/numpy, no I/O).

Conventions (documented so reference tests can reproduce them exactly):
- SMA: simple rolling mean, NaN until `window` observations exist.
- EMA: recursive, alpha = 2/(span+1), seeded with the first observation
  (pandas `adjust=False`), NaN until `span` observations exist.
- RSI: Wilder's smoothing. First average gain/loss = simple mean of the first
  `period` changes, then avg = (prev*(period-1) + current) / period.
- MACD: EMA(fast) - EMA(slow); signal = EMA(MACD, signal span); hist = MACD - signal.
- Volatility: sample std (ddof=1) of daily log returns, annualised by sqrt(252).
- Max drawdown: min over t of (price_t / running_max_t - 1).
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def sma(close: pd.Series, window: int) -> pd.Series:
    return close.rolling(window, min_periods=window).mean()


def ema(close: pd.Series, span: int) -> pd.Series:
    return close.ewm(span=span, adjust=False, min_periods=span).mean()


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 50.0 if avg_gain == 0 else 100.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    values = close.to_numpy(dtype=float)
    n = len(values)
    out = np.full(n, np.nan)
    if n <= period:
        return pd.Series(out, index=close.index)
    delta = np.diff(values)
    gains = np.where(delta > 0, delta, 0.0)
    losses = np.where(delta < 0, -delta, 0.0)
    avg_gain = gains[:period].mean()
    avg_loss = losses[:period].mean()
    out[period] = _rsi_value(avg_gain, avg_loss)
    for i in range(period, n - 1):  # delta[i] is the change into values[i+1]
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out[i + 1] = _rsi_value(avg_gain, avg_loss)
    return pd.Series(out, index=close.index)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close).diff().dropna()


def historical_volatility(close: pd.Series, window: Optional[int] = None,
                          annualize: bool = True) -> Optional[float]:
    """Std-dev of daily log returns (over the last `window` returns if given)."""
    rets = log_returns(close)
    if window is not None:
        rets = rets.iloc[-window:]
    if len(rets) < 2:
        return None
    vol = float(rets.std(ddof=1))
    return vol * float(np.sqrt(TRADING_DAYS)) if annualize else vol


def max_drawdown(close: pd.Series) -> Optional[dict]:
    """Largest peak-to-trough decline. Returns fraction (e.g. -0.25) and dates."""
    if len(close) < 2:
        return None
    running_max = close.cummax()
    dd = close / running_max - 1.0
    trough_date = dd.idxmin()
    peak_date = close.loc[:trough_date].idxmax()
    peak_value = close.loc[peak_date]
    recovered = bool((close.loc[trough_date:] >= peak_value).any())
    return {
        "max_drawdown": float(dd.min()),
        "peak_date": peak_date,
        "trough_date": trough_date,
        "recovered": recovered,
    }


def historical_var(close: pd.Series, confidence: float = 0.95) -> Optional[float]:
    """1-day historical VaR as a positive loss fraction of simple returns."""
    rets = close.pct_change().dropna()
    if len(rets) < 30:
        return None
    return float(-np.quantile(rets, 1.0 - confidence))


def rolling_return_range(close: pd.Series, horizon: int) -> Optional[tuple[float, float]]:
    """(worst, best) simple return over any `horizon`-day window in the history."""
    if len(close) <= horizon:
        return None
    r = close.pct_change(horizon).dropna()
    return float(r.min()), float(r.max())
