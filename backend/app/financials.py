from math import isfinite, sqrt
from statistics import mean, stdev
from typing import Optional, Sequence


def simple_moving_average(values: Sequence[float], period: int) -> list[Optional[float]]:
    _validate_period(period)
    result: list[Optional[float]] = [None] * len(values)
    for index in range(period - 1, len(values)):
        result[index] = mean(values[index - period + 1 : index + 1])
    return result


def exponential_moving_average(
    values: Sequence[float], period: int
) -> list[Optional[float]]:
    _validate_period(period)
    result: list[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return result

    seed_index = period - 1
    result[seed_index] = mean(values[:period])
    multiplier = 2 / (period + 1)
    for index in range(period, len(values)):
        previous = result[index - 1]
        assert previous is not None
        result[index] = (values[index] - previous) * multiplier + previous
    return result


def relative_strength_index(
    values: Sequence[float], period: int = 14
) -> list[Optional[float]]:
    _validate_period(period)
    result: list[Optional[float]] = [None] * len(values)
    if len(values) <= period:
        return result

    changes = [values[index] - values[index - 1] for index in range(1, len(values))]
    average_gain = mean(max(change, 0) for change in changes[:period])
    average_loss = mean(max(-change, 0) for change in changes[:period])
    result[period] = _rsi_value(average_gain, average_loss)

    for index in range(period + 1, len(values)):
        change = changes[index - 1]
        average_gain = (average_gain * (period - 1) + max(change, 0)) / period
        average_loss = (average_loss * (period - 1) + max(-change, 0)) / period
        result[index] = _rsi_value(average_gain, average_loss)
    return result


def moving_average_convergence_divergence(
    values: Sequence[float],
    fast_period: int = 12,
    slow_period: int = 26,
    signal_period: int = 9,
) -> dict[str, list[Optional[float]]]:
    if fast_period >= slow_period:
        raise ValueError("fast_period must be less than slow_period")
    fast = exponential_moving_average(values, fast_period)
    slow = exponential_moving_average(values, slow_period)
    macd: list[Optional[float]] = [None] * len(values)
    for index, (fast_value, slow_value) in enumerate(zip(fast, slow)):
        if fast_value is not None and slow_value is not None:
            macd[index] = fast_value - slow_value

    first_macd_index = next(
        (index for index, value in enumerate(macd) if value is not None), len(values)
    )
    signal_values = [value for value in macd[first_macd_index:] if value is not None]
    signal_ema = exponential_moving_average(signal_values, signal_period)
    signal: list[Optional[float]] = [None] * len(values)
    for offset, value in enumerate(signal_ema):
        signal[first_macd_index + offset] = value
    histogram = [
        macd_value - signal_value
        if macd_value is not None and signal_value is not None
        else None
        for macd_value, signal_value in zip(macd, signal)
    ]
    return {"macd": macd, "signal": signal, "histogram": histogram}


def calculate_financial_ratios(
    metrics: dict, financial_history: Optional[Sequence[dict]] = None
) -> dict[str, Optional[float]]:
    debt_to_equity = _finite_number(metrics.get("debtToEquity"))
    if debt_to_equity is not None:
        debt_to_equity /= 100
    else:
        debt = _finite_number(metrics.get("totalDebt"))
        equity = _finite_number(metrics.get("totalStockholderEquity"))
        debt_to_equity = debt / equity if debt is not None and equity else None

    current_ratio = _finite_number(metrics.get("currentRatio"))
    if current_ratio is None:
        assets = _finite_number(metrics.get("totalCurrentAssets"))
        liabilities = _finite_number(metrics.get("totalCurrentLiabilities"))
        current_ratio = assets / liabilities if assets is not None and liabilities else None

    revenue_growth = _finite_number(metrics.get("revenueGrowth"))
    if revenue_growth is None and financial_history and len(financial_history) >= 2:
        newest = _finite_number(financial_history[0].get("revenue"))
        previous = _finite_number(financial_history[1].get("revenue"))
        if newest is not None and previous:
            revenue_growth = newest / previous - 1

    earnings_growth = _finite_number(metrics.get("earningsGrowth"))
    if earnings_growth is None and financial_history and len(financial_history) >= 2:
        newest_income = _finite_number(financial_history[0].get("net_income"))
        previous_income = _finite_number(financial_history[1].get("net_income"))
        if newest_income is not None and previous_income:
            earnings_growth = newest_income / previous_income - 1

    net_income = _finite_number(metrics.get("netIncomeToCommon"))
    total_revenue = _finite_number(metrics.get("totalRevenue"))
    profit_margin = _finite_number(metrics.get("profitMargins"))
    if profit_margin is None and net_income is not None and total_revenue:
        profit_margin = net_income / total_revenue

    return_on_equity = _finite_number(metrics.get("returnOnEquity"))
    equity = _finite_number(metrics.get("totalStockholderEquity"))
    if return_on_equity is None and net_income is not None and equity:
        return_on_equity = net_income / equity

    return {
        "trailing_pe": _positive_or_none(metrics.get("trailingPE")),
        "forward_pe": _positive_or_none(metrics.get("forwardPE")),
        "price_to_book": _positive_or_none(metrics.get("priceToBook")),
        "debt_to_equity": debt_to_equity,
        "current_ratio": current_ratio,
        "return_on_equity": return_on_equity,
        "profit_margin": profit_margin,
        "revenue_growth": revenue_growth,
        "earnings_growth": earnings_growth,
        "free_cash_flow": _finite_number(metrics.get("freeCashflow")),
    }


def historical_volatility(
    closes: Sequence[float], window: int = 20, annualization: int = 252
) -> Optional[float]:
    _validate_period(window)
    if annualization < 1:
        raise ValueError("annualization must be at least 1")
    returns = _daily_returns(closes)
    if len(returns) < window:
        return None
    return stdev(returns[-window:]) * sqrt(annualization)


def historical_volatility_series(
    closes: Sequence[float], window: int = 20, annualization: int = 252
) -> list[Optional[float]]:
    _validate_period(window)
    if annualization < 1:
        raise ValueError("annualization must be at least 1")
    result: list[Optional[float]] = [None] * len(closes)
    returns = _daily_returns(closes)
    for index in range(window, len(closes)):
        window_returns = returns[index - window : index]
        if len(window_returns) == window:
            result[index] = stdev(window_returns) * sqrt(annualization)
    return result


def calculate_risk_metrics(
    closes: Sequence[float],
    benchmark_closes: Optional[Sequence[float]] = None,
) -> dict[str, Optional[float]]:
    returns = _daily_returns(closes)
    annualized_volatility = stdev(returns) * sqrt(252) if len(returns) > 1 else None
    sorted_returns = sorted(returns)
    value_at_risk = (
        sorted_returns[max(0, int(len(sorted_returns) * 0.05) - 1)]
        if sorted_returns
        else None
    )
    peak = closes[0] if closes else 0
    max_drawdown = 0.0
    for close in closes:
        peak = max(peak, close)
        if peak:
            max_drawdown = min(max_drawdown, close / peak - 1)

    beta = _calculate_beta(returns, _daily_returns(benchmark_closes or []))
    average_return = mean(returns) if returns else None
    sharpe_ratio = (
        average_return / stdev(returns) * sqrt(252)
        if len(returns) > 1 and stdev(returns) != 0
        else None
    )
    return {
        "annualized_volatility": annualized_volatility,
        "max_drawdown": max_drawdown if closes else None,
        "daily_var_95": value_at_risk,
        "sharpe_ratio": sharpe_ratio,
        "beta": beta,
    }


def _daily_returns(values: Optional[Sequence[float]]) -> list[float]:
    if not values:
        return []
    return [
        current / previous - 1
        for previous, current in zip(values, values[1:])
        if previous != 0 and isfinite(previous) and isfinite(current)
    ]


def _finite_number(value: object) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if isfinite(number) else None


def _positive_or_none(value: object) -> Optional[float]:
    number = _finite_number(value)
    return number if number is not None and number > 0 else None


def _calculate_beta(returns: Sequence[float], benchmark: Sequence[float]) -> Optional[float]:
    paired = min(len(returns), len(benchmark))
    if paired < 2:
        return None
    asset_returns = returns[-paired:]
    benchmark_returns = benchmark[-paired:]
    benchmark_variance = stdev(benchmark_returns) ** 2
    if benchmark_variance == 0:
        return None
    covariance = sum(
        (asset_return - mean(asset_returns))
        * (benchmark_return - mean(benchmark_returns))
        for asset_return, benchmark_return in zip(asset_returns, benchmark_returns)
    ) / (paired - 1)
    return covariance / benchmark_variance


def _rsi_value(average_gain: float, average_loss: float) -> float:
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    relative_strength = average_gain / average_loss
    return 100 - 100 / (1 + relative_strength)


def _validate_period(period: int) -> None:
    if period < 1:
        raise ValueError("period must be at least 1")
