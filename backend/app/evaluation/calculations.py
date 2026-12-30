"""Calculation-accuracy self-test: every indicator and ratio the agents use, checked against a second,
independently-written implementation on fixed, known inputs.

This is a live, API-reachable version of the comparisons in tests/test_indicators.py and
tests/test_ratios.py, so "calculation accuracy" (a named evaluation metric in the project brief) is
something a reviewer can run on demand rather than only trust from the test suite. It is deterministic,
needs no network or database, and completes in well under a second.
"""
from __future__ import annotations

import math
import statistics
from datetime import datetime, timezone
from typing import Callable, Optional

import numpy as np
import pandas as pd

from app.analysis import indicators as ind
from app.analysis import ratios as R

TOLERANCE = 1e-6  # looser than float equality, tight enough to catch a real bug


# --------------------------------------------------------------------------- fixed input data
def _synthetic_prices(n: int = 120, seed: int = 20260101) -> pd.Series:
    """A deterministic, reproducible price series (same seed every run, so results are stable)."""
    rng = np.random.default_rng(seed)
    returns = rng.normal(0.0006, 0.013, n)
    prices = 100.0 * np.exp(np.cumsum(returns))
    return pd.Series(prices, index=pd.bdate_range("2025-01-02", periods=n), name="close")


# --------------------------------------------------------------------------- independent references
# Deliberately written again from scratch, in plain Python without pandas, so a bug shared between this
# file and app/analysis would have to be a mistake made twice in two different styles of code.
def _ref_sma(xs: list[float], window: int) -> list[Optional[float]]:
    return [None] * (window - 1) + [sum(xs[i - window + 1:i + 1]) / window for i in range(window - 1, len(xs))]


def _ref_ema(xs: list[float], span: int) -> list[float]:
    alpha, out, prev = 2.0 / (span + 1), [], None
    for x in xs:
        prev = x if prev is None else alpha * x + (1 - alpha) * prev
        out.append(prev)
    return out


def _ref_rsi(xs: list[float], period: int = 14) -> dict[int, float]:
    changes = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    gains, losses = [max(c, 0.0) for c in changes], [max(-c, 0.0) for c in changes]
    avg_gain, avg_loss = sum(gains[:period]) / period, sum(losses[:period]) / period
    out = {period: 100.0 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss)}
    for k in range(period, len(changes)):
        avg_gain = (avg_gain * (period - 1) + gains[k]) / period
        avg_loss = (avg_loss * (period - 1) + losses[k]) / period
        out[k + 1] = 100.0 if avg_loss == 0 else 100 - 100 / (1 + avg_gain / avg_loss)
    return out


def _ref_volatility(xs: list[float]) -> float:
    rets = [math.log(xs[i] / xs[i - 1]) for i in range(1, len(xs))]
    return statistics.stdev(rets) * math.sqrt(252)


def _ref_max_drawdown(xs: list[float]) -> float:
    return min(xs[j] / max(xs[:j + 1]) - 1 for j in range(len(xs)))   # brute force: no running-max trick


# --------------------------------------------------------------------------- comparisons
def _check(name: str, actual: float, expected: float, tolerance: float = TOLERANCE,
          category: str = "indicators", detail: str = "") -> dict:
    dev = abs(actual - expected) if (actual is not None and expected is not None and math.isfinite(actual) and math.isfinite(expected)) else None
    passed = dev is not None and dev <= tolerance
    return {"category": category, "name": name, "actual": actual, "expected": expected,
            "deviation": dev, "tolerance": tolerance, "passed": passed, "detail": detail}


def _indicator_checks() -> list[dict]:
    prices = _synthetic_prices()
    xs = prices.tolist()
    checks = []

    for window in (20, 50):
        ref = _ref_sma(xs, window)
        got = ind.sma(prices, window)
        checks.append(_check(f"SMA({window}), last value", float(got.iloc[-1]), ref[-1],
                             detail=f"{len(xs)}-point synthetic series"))

    for span in (12, 26):
        ref = _ref_ema(xs, span)
        got = ind.ema(prices, span)
        checks.append(_check(f"EMA({span}), last value", float(got.iloc[-1]), ref[-1]))

    ref_rsi = _ref_rsi(xs, 14)
    got_rsi = ind.rsi(prices, 14)
    last_idx = max(ref_rsi)
    checks.append(_check("RSI(14), last value", float(got_rsi.iloc[-1]), ref_rsi[last_idx],
                         detail=f"Wilder smoothing, index {last_idx}"))

    macd = ind.macd(prices)
    ref_line_last = _ref_ema(xs, 12)[-1] - _ref_ema(xs, 26)[-1]
    checks.append(_check("MACD line, last value", float(macd["macd"].iloc[-1]), ref_line_last))

    checks.append(_check("Annualised volatility", ind.historical_volatility(prices), _ref_volatility(xs), tolerance=1e-9))

    dd = ind.max_drawdown(prices)
    checks.append(_check("Maximum drawdown", dd["max_drawdown"], _ref_max_drawdown(xs), tolerance=1e-9,
                         detail="vectorised running-max vs brute-force double loop"))
    return checks


def _ratio_checks() -> list[dict]:
    """Fixed, hand-worked cases (same style as tests/test_ratios.py), run through the real functions."""
    cases: list[tuple[str, float, Callable[[], Optional[float]]]] = [
        ("Revenue growth, 1000 -> 1200", 0.20, lambda: R.growth_rate(1200, 1000)),
        ("CAGR, 100 -> 121 over 2 years", 0.10, lambda: R.cagr(100, 121, 2)),
        ("Net margin, 25 / 200", 0.125, lambda: R.margin(25, 200)),
        ("P/E, price 150, EPS 6", 25.0, lambda: R.pe_ratio(150, 6)),
        ("P/B, price 60, equity 1000, 100 shares", 6.0, lambda: R.pb_ratio(60, 1000, 100)),
        ("ROE, average equity (900, 1000), net income 30", 30 / 950, lambda: R.roe(30, 1000, prior_equity=900)),
        ("Debt/equity, 500 / 250", 2.0, lambda: R.debt_to_equity(500, 250)),
        ("Current ratio, 300 / 200", 1.5, lambda: R.current_ratio(300, 200)),
        ("Interest coverage, 90 / 30", 3.0, lambda: R.interest_coverage(90, 30)),
    ]
    return [_check(name, fn(), expected, category="ratios") for name, expected, fn in cases]


def run_self_test() -> dict:
    checks = _indicator_checks() + _ratio_checks()
    passed = sum(c["passed"] for c in checks)
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "method": "Each value is computed by the production code (app.analysis) and compared against a "
                 "second implementation written independently, on a fixed synthetic dataset.",
        "checks": checks,
        "summary": {"total": len(checks), "passed": passed, "failed": len(checks) - passed,
                   "pass_rate": round(passed / len(checks), 4) if checks else None},
    }
