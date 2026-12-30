"""Financial ratio calculations. Every function returns None when the inputs
are missing or the result would be meaningless (e.g. P/E with negative EPS),
so callers never have to guess and nothing is silently imputed."""
from __future__ import annotations

from typing import Optional


def _ok(*vals: Optional[float]) -> bool:
    return all(v is not None for v in vals)


def safe_div(num: Optional[float], den: Optional[float]) -> Optional[float]:
    if not _ok(num, den) or den == 0:
        return None
    return num / den


def growth_rate(current: Optional[float], previous: Optional[float]) -> Optional[float]:
    """Period-over-period growth. Undefined when the base is <= 0."""
    if not _ok(current, previous) or previous <= 0:
        return None
    return (current - previous) / previous


def cagr(first: Optional[float], last: Optional[float], years: int) -> Optional[float]:
    if not _ok(first, last) or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1.0 / years) - 1.0


def margin(profit: Optional[float], revenue: Optional[float]) -> Optional[float]:
    if not _ok(profit, revenue) or revenue <= 0:
        return None
    return profit / revenue


def pe_ratio(price: Optional[float], eps: Optional[float]) -> Optional[float]:
    if not _ok(price, eps) or eps <= 0:
        return None
    return price / eps


def pb_ratio(price: Optional[float], equity: Optional[float],
             shares: Optional[float]) -> Optional[float]:
    """Price / book value per share (book value per share = equity / shares)."""
    if not _ok(price, equity, shares) or equity <= 0 or shares <= 0:
        return None
    return price / (equity / shares)


def roe(net_income: Optional[float], equity: Optional[float],
        prior_equity: Optional[float] = None) -> Optional[float]:
    """Net income / average equity when prior equity is known, else ending equity."""
    if not _ok(net_income, equity):
        return None
    denom = (equity + prior_equity) / 2.0 if prior_equity is not None else equity
    if denom <= 0:
        return None
    return net_income / denom


def debt_to_equity(debt: Optional[float], equity: Optional[float]) -> Optional[float]:
    if not _ok(debt, equity) or equity <= 0:
        return None
    return debt / equity


def current_ratio(current_assets: Optional[float],
                  current_liabilities: Optional[float]) -> Optional[float]:
    if not _ok(current_assets, current_liabilities) or current_liabilities <= 0:
        return None
    return current_assets / current_liabilities


def interest_coverage(operating_income: Optional[float],
                      interest_expense: Optional[float]) -> Optional[float]:
    if not _ok(operating_income, interest_expense) or interest_expense <= 0:
        return None
    return operating_income / interest_expense
