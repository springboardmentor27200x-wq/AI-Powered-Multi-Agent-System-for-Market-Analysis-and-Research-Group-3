import math
import statistics
from datetime import date

import numpy as np
import pandas as pd
import pytest
from fastapi import HTTPException

from app.analysis.agents import fundamental_agent, news_agent, risk_agent, technical_agent
from app.analysis.schemas import StockAnalysis
from app.db.models import User
from app.routes import analysis as analysis_routes
from app.analysis.calculations import fundamental_ratios, risk_metrics, technical_indicators


def reference_ema(values, span):
    alpha = 2 / (span + 1)
    output = [float(values[0])]
    for value in values[1:]:
        output.append(alpha * float(value) + (1 - alpha) * output[-1])
    return output


def reference_rsi(values, period=14):
    changes = [right - left for left, right in zip(values, values[1:])]
    gains = [max(change, 0) for change in changes]
    losses = [max(-change, 0) for change in changes]
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period
    for gain, loss in zip(gains[period:], losses[period:]):
        average_gain = (average_gain * (period - 1) + gain) / period
        average_loss = (average_loss * (period - 1) + loss) / period
    if average_loss == 0:
        return 100.0 if average_gain > 0 else 50.0
    return 100 - 100 / (1 + average_gain / average_loss)


def test_fundamental_ratios_match_independent_arithmetic_and_fallbacks():
    result = fundamental_ratios({
        "currentPrice": 24.0,
        "trailingEps": 3.0,
        "bookValue": 12.0,
        "netIncomeToCommon": 18.0,
        "totalStockholderEquity": 90.0,
        "trailingPE": 99.0,
        "priceToBook": 99.0,
        "returnOnEquity": 0.99,
    })
    assert result["ratios"] == {"pe": 8.0, "pb": 2.0, "roe": 0.2}
    assert set(result["calculation_sources"].values()) == {"calculated_from_raw_fields"}

    fallback = fundamental_ratios({"trailingPE": 10.5, "priceToBook": 1.8, "returnOnEquity": 0.14})
    assert fallback["ratios"] == {"pe": 10.5, "pb": 1.8, "roe": 0.14}
    assert set(fallback["calculation_sources"].values()) == {"provider_ratio"}


def test_technical_indicators_match_independent_sma_ema_rsi_and_macd():
    changes = [1.0, -0.5, 2.0, -1.5, 0.2, -0.3, 1.2, -0.7, 0.4, 1.1] * 5
    values = [100.0]
    for change in changes:
        values.append(values[-1] + change)
    closes = pd.Series(values, index=pd.bdate_range("2025-01-01", periods=len(values)))

    result = technical_indicators(closes)
    ema_12 = reference_ema(values, 12)
    ema_26 = reference_ema(values, 26)
    macd = [fast - slow for fast, slow in zip(ema_12, ema_26)]
    signal = reference_ema(macd[25:], 9)[-1]

    assert result["latest"]["sma_20"] == pytest.approx(sum(values[-20:]) / 20)
    assert result["latest"]["ema_20"] == pytest.approx(reference_ema(values, 20)[-1])
    assert result["latest"]["rsi_14"] == pytest.approx(reference_rsi(values))
    assert result["latest"]["macd"] == pytest.approx(macd[-1])
    assert result["latest"]["macd_signal"] == pytest.approx(signal)
    assert result["latest"]["macd_histogram"] == pytest.approx(macd[-1] - signal)
    assert result["minimum_observations"]["rsi_14"] == 15
    short_index = pd.bdate_range("2025-01-01", periods=14)
    full_index = pd.bdate_range("2025-01-01", periods=15)
    assert technical_indicators(pd.Series(range(1, 15), index=short_index))["latest"]["rsi_14"] is None
    assert technical_indicators(pd.Series(range(1, 16), index=full_index))["latest"]["rsi_14"] == pytest.approx(100.0)


def test_technical_agent_uses_warmup_but_returns_only_requested_dates():
    closes = pd.Series(range(1, 81), index=pd.bdate_range("2025-01-01", periods=80), dtype=float)
    visible_from = closes.index[-7].date()
    result = technical_agent(closes, visible_from=visible_from)

    sma_points = result["data"]["series"]["sma_20"]
    assert len(sma_points) == 7
    assert sma_points[0]["date"] == visible_from.isoformat()
    assert sma_points[-1]["value"] == pytest.approx(sum(range(61, 81)) / 20)
    assert result["data"]["latest"]["ema_20"] is not None
    assert result["status"] == "completed"


def test_risk_metrics_match_independent_return_statistics():
    closes = pd.Series([100.0, 110.0, 99.0, 108.9])
    returns = [0.1, -0.1, 0.1]
    result = risk_metrics(closes)

    assert result["observations"] == 3
    assert result["annualized_volatility"] == pytest.approx(statistics.stdev(returns) * math.sqrt(252))
    assert result["historical_var_95_daily"] == pytest.approx(0.08)
    assert result["max_drawdown"] == pytest.approx(-0.1)
    assert risk_metrics(pd.Series([100.0, 90.0, 99.0]))["max_drawdown"] == pytest.approx(-0.1)


def test_all_four_agent_outputs_validate_against_typed_schema():
    closes = pd.Series(range(1, 50), index=pd.bdate_range("2025-01-01", periods=49), dtype=float)
    payload = {
        "symbol": "RELIANCE.NS",
        "data_symbol": "RELIANCE.NS",
        "fundamental": fundamental_agent({"trailingPE": 20.0, "priceToBook": 3.0, "returnOnEquity": 0.12}),
        "technical": technical_agent(closes),
        "news": news_agent("RELIANCE.NS", {"articles": [], "window_days": 7}),
        "risk": risk_agent(closes),
    }
    parsed = StockAnalysis.model_validate(payload)
    assert parsed.fundamental.data.ratios.pe == 20.0
    assert parsed.technical.data.latest.sma_20 is not None
    assert parsed.news.data.article_count == 0
    assert parsed.risk.data.observations == 48


def test_analysis_keeps_warmup_indicators_and_contains_provider_failures(monkeypatch):
    start = date(2025, 2, 24)
    end = date(2025, 3, 3)
    all_dates = pd.bdate_range(end=end, periods=45)
    all_points = [{"date": day.date().isoformat(), "close": 100.0 + index} for index, day in enumerate(all_dates)]
    selected_points = [point for point in all_points if point["date"] >= start.isoformat()]
    monkeypatch.setattr(analysis_routes, "resolve_date_range", lambda *_args: (start, end, "Test range"))
    monkeypatch.setattr(analysis_routes, "fetch_best_price_points", lambda *_args, **_kwargs: ("RELIANCE.NS", selected_points, None, {}))
    monkeypatch.setattr(analysis_routes, "fetch_price_points", lambda *_args: (all_points, None, {}))

    class BrokenTicker:
        @property
        def info(self):
            raise RuntimeError("provider unavailable")

    monkeypatch.setattr(analysis_routes.yf, "Ticker", lambda _symbol: BrokenTicker())
    def unavailable_news(_symbol):
        raise HTTPException(503, "news unavailable")

    monkeypatch.setattr(analysis_routes, "fetch_company_news", unavailable_news)

    result = analysis_routes.get_stock_analysis(
        symbol="RELIANCE.NS", range_mode="since_year", start_year=2025, years=5,
        year=2025, month=2, force_exchange=False,
        current_user=User(id=1, email="user@example.com", username="user", password_hash="hash"),
    )
    parsed = StockAnalysis.model_validate(result)

    assert parsed.fundamental.status == "unavailable"
    assert parsed.news.status == "unavailable"
    assert parsed.risk.data.observations == len(selected_points) - 1
    assert parsed.technical.data.latest.sma_20 is not None
    assert all(point.date >= start.isoformat() for point in parsed.technical.data.series["sma_20"])
    assert len(parsed.technical.data.series["sma_20"]) == len(selected_points)
