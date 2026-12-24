import math

import numpy as np
import pandas as pd


def _clean(values: pd.Series) -> pd.Series:
    return pd.to_numeric(values, errors="coerce").replace([np.inf, -np.inf], np.nan)


def technical_indicators(closes: pd.Series) -> dict:
    close = _clean(closes).dropna()
    sma = close.rolling(20, min_periods=20).mean()
    ema = close.ewm(span=20, adjust=False, min_periods=20).mean()

    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)
    gain_values = gains.to_numpy(dtype=float)
    loss_values = losses.to_numpy(dtype=float)
    avg_gain_values = np.full(len(close), np.nan)
    avg_loss_values = np.full(len(close), np.nan)
    if len(close) >= 15:
        avg_gain_values[14] = float(np.mean(gain_values[1:15]))
        avg_loss_values[14] = float(np.mean(loss_values[1:15]))
        for position in range(15, len(close)):
            avg_gain_values[position] = (avg_gain_values[position - 1] * 13 + gain_values[position]) / 14
            avg_loss_values[position] = (avg_loss_values[position - 1] * 13 + loss_values[position]) / 14
    avg_gain = pd.Series(avg_gain_values, index=close.index)
    avg_loss = pd.Series(avg_loss_values, index=close.index)
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
    rsi = rsi.mask((avg_loss == 0) & (avg_gain == 0), 50)

    macd_line = close.ewm(span=12, adjust=False, min_periods=26).mean() - close.ewm(
        span=26, adjust=False, min_periods=26
    ).mean()
    signal = macd_line.ewm(span=9, adjust=False, min_periods=9).mean()
    histogram = macd_line - signal

    def points(series):
        return [
            {"date": index.date().isoformat(), "value": float(value)}
            for index, value in series.items()
            if pd.notna(value) and math.isfinite(float(value))
        ]

    latest = {
        "sma_20": float(sma.dropna().iloc[-1]) if not sma.dropna().empty else None,
        "ema_20": float(ema.dropna().iloc[-1]) if not ema.dropna().empty else None,
        "rsi_14": float(rsi.dropna().iloc[-1]) if not rsi.dropna().empty else None,
        "macd": float(macd_line.dropna().iloc[-1]) if not macd_line.dropna().empty else None,
        "macd_signal": float(signal.dropna().iloc[-1]) if not signal.dropna().empty else None,
        "macd_histogram": float(histogram.dropna().iloc[-1]) if not histogram.dropna().empty else None,
    }
    return {
        "latest": latest,
        "series": {"sma_20": points(sma), "ema_20": points(ema), "rsi_14": points(rsi),
                   "macd": points(macd_line), "macd_signal": points(signal), "macd_histogram": points(histogram)},
        "minimum_observations": {"sma_20": 20, "ema_20": 20, "rsi_14": 15, "macd": 26, "macd_signal": 34},
        "method": "SMA(20); EMA(20); Wilder RSI(14); MACD(12,26,9); close prices",
    }


def risk_metrics(closes: pd.Series) -> dict:
    close = _clean(closes).dropna()
    returns = close.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    if returns.empty:
        return {"observations": 0, "annualized_volatility": None, "historical_var_95_daily": None,
                "max_drawdown": None, "method": "Daily close-to-close simple returns; 252 trading days."}
    wealth = pd.concat([pd.Series([1.0]), (1 + returns).reset_index(drop=True)], ignore_index=True).cumprod()
    drawdown = wealth / wealth.cummax() - 1
    return {
        "observations": int(len(returns)),
        "annualized_volatility": float(returns.std(ddof=1) * math.sqrt(252)) if len(returns) > 1 else None,
        "historical_var_95_daily": float(max(0.0, -returns.quantile(0.05))),
        "max_drawdown": float(drawdown.min()),
        "method": "Daily close-to-close simple returns; sample standard deviation annualized by sqrt(252); empirical 5th percentile loss; compounded-wealth peak-to-trough drawdown.",
    }


def fundamental_ratios(info: dict) -> dict:
    def finite_number(value):
        try:
            value = float(value)
            return value if math.isfinite(value) else None
        except (TypeError, ValueError):
            return None

    # Use raw fundamentals to reproduce the ratios when Yahoo provides them.
    price = finite_number(info.get("currentPrice") or info.get("regularMarketPrice"))
    eps = finite_number(info.get("trailingEps"))
    book_value = finite_number(info.get("bookValue"))
    net_income = finite_number(info.get("netIncomeToCommon"))
    equity = finite_number(info.get("totalStockholderEquity"))
    provider_fields = {"pe": "trailingPE", "pb": "priceToBook", "roe": "returnOnEquity"}
    calculated = {
        "pe": price / eps if price is not None and eps not in (None, 0) else None,
        "pb": price / book_value if price is not None and book_value not in (None, 0) else None,
        "roe": net_income / equity if net_income is not None and equity not in (None, 0) else None,
    }
    ratios = {}
    sources = {}
    for key, field in provider_fields.items():
        provider_value = finite_number(info.get(field))
        if calculated[key] is not None and math.isfinite(calculated[key]):
            ratios[key] = calculated[key]
            sources[key] = "calculated_from_raw_fields"
        else:
            ratios[key] = provider_value
            sources[key] = "provider_ratio" if provider_value is not None else "unavailable"
    return {"ratios": ratios, "calculation_sources": sources,
            "source_fields": {"price": "currentPrice or regularMarketPrice", "eps": "trailingEps",
                              "book_value_per_share": "bookValue", "net_income": "netIncomeToCommon",
                              "shareholders_equity": "totalStockholderEquity", **provider_fields},
            "method": "Trailing P/E = current price / trailing EPS; P/B = current price / book value per share; ROE = net income to common / total stockholders equity. Provider ratios are fallback values when raw fields are unavailable.",
            "limitations": ["Ratios depend on provider-reported fundamentals and may be unavailable or stale."]}
