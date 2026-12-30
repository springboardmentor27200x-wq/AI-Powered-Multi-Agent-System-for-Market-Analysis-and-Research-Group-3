"""Validate indicators against independent, loop-based reference implementations
and hand-computed values."""
import math
import statistics

import numpy as np
import pandas as pd
from numpy.testing import assert_allclose

from app.analysis import indicators as ind
from tests.helpers import make_prices


# ---- independent references (plain Python, no pandas rolling/ewm) ----------
def ref_sma(xs, w):
    return [None] * (w - 1) + [sum(xs[i - w + 1:i + 1]) / w for i in range(w - 1, len(xs))]


def ref_ema(xs, span):
    a = 2.0 / (span + 1)
    out, prev = [], None
    for x in xs:
        prev = x if prev is None else a * x + (1 - a) * prev
        out.append(prev)
    return out  # valid from index span-1


def ref_rsi(xs, period=14):
    changes = [xs[i] - xs[i - 1] for i in range(1, len(xs))]
    gains = [max(c, 0) for c in changes]
    losses = [max(-c, 0) for c in changes]
    ag, al = sum(gains[:period]) / period, sum(losses[:period]) / period
    out = {period: 100 - 100 / (1 + ag / al)}
    for k in range(period, len(changes)):
        ag = (ag * (period - 1) + gains[k]) / period
        al = (al * (period - 1) + losses[k]) / period
        out[k + 1] = 100 - 100 / (1 + ag / al)
    return out


# ---- tests -----------------------------------------------------------------
def test_sma_hand_computed():
    s = pd.Series([1, 2, 3, 4, 5], dtype=float)
    r = ind.sma(s, 3)
    assert r.iloc[:2].isna().all()
    assert_allclose(r.iloc[2:].to_numpy(), [2, 3, 4])


def test_sma_matches_reference():
    p = make_prices()
    ref = ref_sma(p.tolist(), 50)
    got = ind.sma(p, 50)
    assert got.iloc[:49].isna().all()
    assert_allclose(got.iloc[49:].to_numpy(), ref[49:], rtol=1e-10)


def test_ema_matches_reference():
    p = make_prices()
    for span in (12, 26, 50):
        ref = ref_ema(p.tolist(), span)
        got = ind.ema(p, span)
        assert got.iloc[:span - 1].isna().all()
        assert_allclose(got.iloc[span - 1:].to_numpy(), ref[span - 1:], rtol=1e-10)


def test_rsi_matches_wilder_reference():
    p = make_prices()
    ref = ref_rsi(p.tolist(), 14)
    got = ind.rsi(p, 14)
    assert got.iloc[:14].isna().all()
    for i, v in ref.items():
        assert math.isclose(got.iloc[i], v, rel_tol=1e-9), i
    assert ((got.dropna() >= 0) & (got.dropna() <= 100)).all()


def test_rsi_extremes():
    up = pd.Series(np.arange(1.0, 40.0))
    down = pd.Series(np.arange(40.0, 1.0, -1.0))
    flat = pd.Series([10.0] * 40)
    assert ind.rsi(up).iloc[-1] == 100.0
    assert ind.rsi(down).iloc[-1] == 0.0
    assert ind.rsi(flat).iloc[-1] == 50.0


def test_macd_matches_reference():
    p = make_prices()
    xs = p.tolist()
    e12, e26 = ref_ema(xs, 12), ref_ema(xs, 26)
    line = [a - b for a, b in zip(e12, e26)][25:]       # valid from index 25
    sig = ref_ema(line, 9)                              # valid from index 25+8
    got = ind.macd(p)
    assert_allclose(got["macd"].iloc[25:].to_numpy(), line, rtol=1e-9, atol=1e-12)
    assert_allclose(got["signal"].iloc[33:].to_numpy(), sig[8:], rtol=1e-9, atol=1e-12)
    assert_allclose(got["hist"].iloc[33:].to_numpy(),
                    got["macd"].iloc[33:].to_numpy() - got["signal"].iloc[33:].to_numpy())
    assert got["signal"].iloc[:33].isna().all()


def test_historical_volatility_matches_statistics_module():
    p = make_prices()
    xs = p.tolist()
    rets = [math.log(xs[i] / xs[i - 1]) for i in range(1, len(xs))]
    expected = statistics.stdev(rets) * math.sqrt(252)
    assert math.isclose(ind.historical_volatility(p), expected, rel_tol=1e-10)
    expected_20 = statistics.stdev(rets[-20:]) * math.sqrt(252)
    assert math.isclose(ind.historical_volatility(p, window=20), expected_20, rel_tol=1e-10)


def test_max_drawdown_hand_computed():
    idx = pd.date_range("2024-01-01", periods=4)
    p = pd.Series([100.0, 120.0, 90.0, 110.0], index=idx)
    r = ind.max_drawdown(p)
    assert math.isclose(r["max_drawdown"], -0.25)
    assert r["peak_date"] == idx[1] and r["trough_date"] == idx[2]
    assert r["recovered"] is False
    p2 = pd.Series([100.0, 120.0, 90.0, 125.0], index=idx)
    assert ind.max_drawdown(p2)["recovered"] is True


def test_max_drawdown_matches_bruteforce():
    p = make_prices(n=200, seed=3)
    xs = p.tolist()
    worst = min(xs[j] / max(xs[:j + 1]) - 1 for j in range(len(xs)))
    assert math.isclose(ind.max_drawdown(p)["max_drawdown"], worst, rel_tol=1e-12)


def test_var_is_positive_loss_and_needs_enough_data():
    p = make_prices()
    v = ind.historical_var(p, 0.95)
    assert v is not None and v > 0
    assert ind.historical_var(p.iloc[:10]) is None


def test_rolling_return_range():
    p = pd.Series([100.0, 110.0, 99.0, 120.0, 90.0])
    worst, best = ind.rolling_return_range(p, 2)   # 99/100-1, 120/110-1, 90/99-1
    assert math.isclose(worst, 90 / 99 - 1) and math.isclose(best, 120 / 110 - 1)
