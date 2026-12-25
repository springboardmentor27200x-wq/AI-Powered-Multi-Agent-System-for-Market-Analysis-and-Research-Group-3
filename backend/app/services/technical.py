"""Standalone technical analysis of validated daily adjusted closes."""

from datetime import UTC, datetime
from math import isfinite, sqrt
from statistics import fmean, stdev

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Instrument, Period
from app.schemas.agents import AnalysisInput, IndicatorPoint, TechnicalResult
from app.schemas.instruments import PriceBarOut, PriceSeriesOut
from app.services.ingestion import get_price_series, instrument_ref, price_source


def price_metrics(closes):
    returns = []
    previous = peak = drawdown = None
    missing = valid = 0
    for close in closes:
        if close is None or not isfinite(close) or close <= 0:
            previous = None
            missing += 1
            continue
        valid += 1
        if previous is not None:
            returns.append(close / previous - 1)
        peak = max(close, peak or close)
        drawdown = min(drawdown or 0, close / peak - 1)
        previous = close
    volatility = stdev(returns) * sqrt(252) if len(returns) >= 2 else None
    return volatility, drawdown if valid >= 2 else None, missing


def smooth(values: list[float], window: int, alpha: float) -> list[float | None]:
    """Seed the recurrence with the first complete window's arithmetic mean."""
    result: list[float | None] = [None] * len(values)
    if len(values) >= window:
        previous = fmean(values[:window])
        result[window - 1] = previous
        for i in range(window, len(values)):
            previous += alpha * (values[i] - previous)
            result[i] = previous
    return result


def fill_segment(points: list[IndicatorPoint], start: int, closes: list[float]) -> None:
    ema = smooth(closes, 20, 2 / 21)
    fast = smooth(closes, 12, 2 / 13)
    slow = smooth(closes, 26, 2 / 27)
    changes = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    gains = smooth([max(change, 0) for change in changes], 14, 1 / 14)
    losses = smooth([max(-change, 0) for change in changes], 14, 1 / 14)
    macd = []
    for i in range(len(closes)):
        point = points[start + i]
        point.ema = ema[i]
        if i >= 19:
            point.sma = fmean(closes[i - 19 : i + 1])
        if i >= 14:
            gain, loss = gains[i - 1], losses[i - 1]
            point.rsi = 100 * (gain / (gain + loss)) if gain or loss else 50
        if i >= 25:
            point.macd = fast[i] - slow[i]
            macd.append(point.macd)
    for offset, signal in enumerate(smooth(macd, 9, 0.2)):
        if signal is not None:
            point = points[start + 25 + offset]
            point.macd_signal = signal
            point.macd_histogram = point.macd - signal


def indicator_series(bars: list[PriceBarOut]) -> tuple[list[IndicatorPoint], int]:
    points = []
    closes = []
    missing = 0
    for i, bar in enumerate(bars):
        points.append(IndicatorPoint(date=bar.date, sma=None, ema=None, rsi=None, macd=None))
        if bar.adj_close is None or not isfinite(bar.adj_close) or bar.adj_close <= 0:
            fill_segment(points, i - len(closes), closes)
            closes.clear()
            missing += 1
        else:
            closes.append(bar.adj_close)
    fill_segment(points, len(points) - len(closes), closes)
    return points, missing


def analyze(
    db: Session, instrument: Instrument, period: Period, settings: Settings, refresh: bool = False
) -> TechnicalResult:
    prices = get_price_series(db, instrument, period, settings=settings, refresh=refresh)
    return analyze_prices(instrument, prices)


def analyze_prices(instrument: Instrument, prices: PriceSeriesOut) -> TechnicalResult:
    points, missing = indicator_series(prices.bars)
    limitations = []
    if missing:
        limitations.append(f"{missing} invalid adjusted closes interrupted the indicator history.")
    if prices.quality.status != "ok":
        limitations.append(f"Input price quality is {prices.quality.status}.")
    if not points or points[-1].macd_signal is None:
        limitations.append("The latest bar lacks the 34 valid observations for all indicators.")
    findings = []
    if points and points[-1].rsi is not None:
        latest = points[-1]
        findings.append(f"RSI(14) was {latest.rsi:.2f} on {latest.date}.")
        if latest.macd is not None:
            findings.append(f"MACD(12,26) was {latest.macd:.4g}.")
        if latest.sma is not None and latest.macd is not None:
            close = prices.bars[-1].adj_close
            if close > latest.sma and latest.macd > 0:
                trend = "Upward"
            elif close < latest.sma and latest.macd < 0:
                trend = "Downward"
            else:
                trend = "Mixed or flat"
            findings.append(
                f"{trend} trend on {latest.date}: adjusted close {close:.2f}, "
                f"20-session average {latest.sma:.2f}, MACD {latest.macd:.2f}."
            )
    volatility, _, _ = price_metrics(bar.adj_close for bar in prices.bars)
    available = any(point.rsi is not None for point in points)
    status = "unavailable" if not available else "partial" if limitations else "success"
    return TechnicalResult(
        agent="technical",
        request=AnalysisInput(
            instrument=instrument_ref(instrument),
            period=prices.period,
            as_of=points[-1].date if points else datetime.now(UTC).date(),
        ),
        status=status,
        indicators=points,
        annualized_volatility=volatility,
        sources=[price_source(instrument.provider_symbol, prices)],
        findings=findings,
        limitations=limitations,
    )
