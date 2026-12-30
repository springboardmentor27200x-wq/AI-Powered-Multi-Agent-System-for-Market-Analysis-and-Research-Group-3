import math

from app.analysis import ratios as r


def test_growth_and_cagr():
    assert math.isclose(r.growth_rate(120, 100), 0.20)
    assert r.growth_rate(50, 100) == -0.5
    assert r.growth_rate(10, 0) is None
    assert r.growth_rate(10, -5) is None          # base <= 0 is undefined
    assert math.isclose(r.cagr(100, 121, 2), 0.10)
    assert r.cagr(-1, 5, 2) is None


def test_margins():
    assert math.isclose(r.margin(25, 200), 0.125)
    assert r.margin(25, 0) is None
    assert r.margin(None, 200) is None


def test_valuation():
    assert math.isclose(r.pe_ratio(150, 6), 25.0)
    assert r.pe_ratio(150, -2) is None            # negative EPS: not meaningful
    assert r.pe_ratio(150, 0) is None
    assert math.isclose(r.pb_ratio(60, 1000, 100), 6.0)   # BVPS = 10
    assert r.pb_ratio(60, -5, 100) is None


def test_roe_average_vs_ending_equity():
    assert math.isclose(r.roe(30, 200), 0.15)
    assert math.isclose(r.roe(30, 200, prior_equity=100), 0.20)   # 30 / avg(200,100)
    assert r.roe(30, -10) is None


def test_leverage_and_liquidity():
    assert math.isclose(r.debt_to_equity(500, 250), 2.0)
    assert r.debt_to_equity(500, 0) is None
    assert math.isclose(r.current_ratio(300, 200), 1.5)
    assert math.isclose(r.interest_coverage(90, 30), 3.0)
    assert r.interest_coverage(90, 0) is None
