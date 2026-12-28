"""Pure financial-ratio functions (no network, no pandas) so they can be unit-tested against hand calculations.

Every function returns None when the ratio cannot be computed
(missing input, NaN, zero/negative denominator) instead of guessing a number.
"""
from typing import Optional


def _ok(*values) -> bool:
    return all(v is not None and v == v for v in values)   # v == v is False for NaN


def pe_ratio(price: Optional[float], eps: Optional[float]) -> Optional[float]:
    """Price / EPS. Not meaningful when EPS <= 0."""
    if not _ok(price, eps) or eps <= 0:
        return None
    return round(price / eps, 2)


def pb_ratio(market_cap: Optional[float], equity: Optional[float]) -> Optional[float]:
    """Market capitalisation / shareholders' equity."""
    if not _ok(market_cap, equity) or equity <= 0:
        return None
    return round(market_cap / equity, 2)


def roe_pct(net_income: Optional[float], equity: Optional[float]) -> Optional[float]:
    """Net income / shareholders' equity x 100 (year-end equity)."""
    if not _ok(net_income, equity) or equity <= 0:
        return None
    return round(net_income / equity * 100, 2)


def net_margin_pct(net_income: Optional[float], revenue: Optional[float]) -> Optional[float]:
    """Net income / revenue x 100."""
    if not _ok(net_income, revenue) or revenue <= 0:
        return None
    return round(net_income / revenue * 100, 2)


def debt_to_equity(total_debt: Optional[float], equity: Optional[float]) -> Optional[float]:
    """Total debt / shareholders' equity (ratio, e.g. 0.1 = 10%)."""
    if not _ok(total_debt, equity) or equity <= 0:
        return None
    return round(total_debt / equity, 2)


def current_ratio(current_assets: Optional[float], current_liabilities: Optional[float]) -> Optional[float]:
    """Current assets / current liabilities."""
    if not _ok(current_assets, current_liabilities) or current_liabilities <= 0:
        return None
    return round(current_assets / current_liabilities, 2)


def growth_pct(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    """(current - previous) / previous x 100. Undefined when previous <= 0."""
    if not _ok(current, previous) or previous <= 0:
        return None
    return round((current - previous) / previous * 100, 2)