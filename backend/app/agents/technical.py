"""Technical Analysis Agent: indicators, chart series and rule-based conditions.
Fully deterministic - no LLM is needed, so results are reproducible."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from app.analysis import indicators as ind
from app.agents.schemas import AgentOutput, AgentStatus, Finding, Metric
from app.agents.common import failed, guarded

MIN_ROWS = 35   # enough for MACD(26) + signal(9)
DISCLAIMER = ("Technical indicators describe historical market conditions and are not "
              "guaranteed predictions.")


def validate_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Light defensive validation (Milestone 1 should already have done the heavy lifting)."""
    issues: list[str] = []
    df = df.copy()
    df.columns = [str(c).lower() for c in df.columns]
    missing = {"open", "high", "low", "close", "volume"} - set(df.columns)
    if missing:
        raise ValueError(f"Missing OHLCV columns: {sorted(missing)}")
    df.index = pd.to_datetime(df.index)
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)
    if df.index.has_duplicates:
        n = int(df.index.duplicated().sum())
        df = df[~df.index.duplicated(keep="last")]
        issues.append(f"Removed {n} duplicate date(s).")
    if not df.index.is_monotonic_increasing:
        df = df.sort_index()
    n_nan = int(df["close"].isna().sum())
    if n_nan:
        df = df.dropna(subset=["close"])
        issues.append(f"Dropped {n_nan} row(s) with missing close.")
    bad = int((df["close"] <= 0).sum())
    if bad:
        df = df[df["close"] > 0]
        issues.append(f"Dropped {bad} row(s) with non-positive close.")
    inconsistent = int((df["high"] < df["low"]).sum())
    if inconsistent:
        issues.append(f"{inconsistent} row(s) have high < low (kept; close prices used for indicators).")
    return df, issues


def _last(s: pd.Series) -> Optional[float]:
    s = s.dropna()
    return float(s.iloc[-1]) if len(s) else None


def _series(s: pd.Series, n: int) -> list:
    return [None if pd.isna(v) else round(float(v), 6) for v in s.iloc[-n:]]


class TechnicalAnalysisAgent:
    name = "technical"

    def run(self, ticker: str, prices: pd.DataFrame, chart_points: int = 250) -> AgentOutput:
        return guarded(self.name, ticker, lambda: self._analyze(ticker, prices, chart_points))

    def _analyze(self, ticker: str, prices: pd.DataFrame, chart_points: int) -> AgentOutput:
        df, issues = validate_ohlcv(prices)
        if len(df) < MIN_ROWS:
            return failed(self.name, ticker,
                          f"Need at least {MIN_ROWS} valid price rows, got {len(df)}.",
                          limitations=issues)
        close = df["close"].astype(float)
        sma20, sma50, sma200 = ind.sma(close, 20), ind.sma(close, 50), ind.sma(close, 200)
        ema12, ema26 = ind.ema(close, 12), ind.ema(close, 26)
        rsi14 = ind.rsi(close, 14)
        m = ind.macd(close)

        def metric(name, val, unit="price", note=None):
            return Metric(name=name, value=val, unit=unit, kind="calculated", note=note)

        last_close = float(close.iloc[-1])
        metrics = {
            "last_close": metric("last_close", last_close),
            "sma_20": metric("sma_20", _last(sma20)),
            "sma_50": metric("sma_50", _last(sma50)),
            "sma_200": metric("sma_200", _last(sma200),
                              note=None if len(df) >= 200 else "Needs 200 rows of history."),
            "ema_12": metric("ema_12", _last(ema12)),
            "ema_26": metric("ema_26", _last(ema26)),
            "rsi_14": metric("rsi_14", _last(rsi14), "index"),
            "macd": metric("macd", _last(m["macd"])),
            "macd_signal": metric("macd_signal", _last(m["signal"])),
            "macd_hist": metric("macd_hist", _last(m["hist"])),
            "hist_vol_annualized": metric("hist_vol_annualized", ind.historical_volatility(close), "ratio"),
            "hist_vol_20d_annualized": metric("hist_vol_20d_annualized",
                                              ind.historical_volatility(close, window=20), "ratio"),
        }

        findings, score, signals = [], 0, 0

        def signal(bull: Optional[bool], text_bull: str, text_bear: str, evidence: list[str]):
            nonlocal score, signals
            if bull is None:
                return
            signals += 1
            score += 1 if bull else -1
            findings.append(Finding(statement=text_bull if bull else text_bear,
                                    kind="calculated", severity="info", evidence=evidence))

        s50, s200 = _last(sma50), _last(sma200)
        e12, e26 = _last(ema12), _last(ema26)
        macd_v, sig_v = _last(m["macd"]), _last(m["signal"])
        signal(None if s50 is None else last_close > s50,
               "Price is above its 50-day SMA.", "Price is below its 50-day SMA.",
               ["last_close", "sma_50"])
        signal(None if s50 is None or s200 is None else s50 > s200,
               "50-day SMA is above the 200-day SMA.", "50-day SMA is below the 200-day SMA.",
               ["sma_50", "sma_200"])
        signal(None if e12 is None or e26 is None else e12 > e26,
               "12-day EMA is above the 26-day EMA.", "12-day EMA is below the 26-day EMA.",
               ["ema_12", "ema_26"])
        signal(None if macd_v is None or sig_v is None else macd_v > sig_v,
               "MACD is above its signal line.", "MACD is below its signal line.",
               ["macd", "macd_signal"])

        diff = (sma50 - sma200).dropna()
        if len(diff) > 20:
            before, now = diff.iloc[-21], diff.iloc[-1]
            if before < 0 < now:
                findings.append(Finding(statement="A golden cross (50-day SMA crossing above the 200-day SMA) occurred in the last 20 sessions.",
                                        kind="calculated", severity="info", evidence=["sma_50", "sma_200"]))
            elif before > 0 > now:
                findings.append(Finding(statement="A death cross (50-day SMA crossing below the 200-day SMA) occurred in the last 20 sessions.",
                                        kind="calculated", severity="info", evidence=["sma_50", "sma_200"]))

        r = _last(rsi14)
        if r is not None and r >= 70:
            findings.append(Finding(statement=f"RSI(14) is {r:.1f}, in the conventional overbought zone (>=70).",
                                    kind="calculated", severity="low", evidence=["rsi_14"]))
        elif r is not None and r <= 30:
            findings.append(Finding(statement=f"RSI(14) is {r:.1f}, in the conventional oversold zone (<=30).",
                                    kind="calculated", severity="low", evidence=["rsi_14"]))

        if signals < 2:
            trend = "insufficient_data"
        elif score >= 2:
            trend = "upward"
        elif score <= -2:
            trend = "downward"
        else:
            trend = "mixed"
        findings.insert(0, Finding(
            statement=f"Selected indicators show a {trend.replace('_', ' ')} trend "
                      f"({score:+d} net across {signals} signals).",
            kind="interpretation", severity="info"))

        limitations = list(issues) + [DISCLAIMER]
        if len(df) < 200:
            limitations.append("Fewer than 200 rows of history: 200-day SMA and golden/death-cross checks unavailable.")
        status = AgentStatus.SUCCESS if len(df) >= 200 else AgentStatus.PARTIAL

        chart = {
            "dates": [d.strftime("%Y-%m-%d") for d in df.index[-chart_points:]],
            "open": _series(df["open"], chart_points), "high": _series(df["high"], chart_points),
            "low": _series(df["low"], chart_points), "close": _series(close, chart_points),
            "volume": _series(df["volume"], chart_points),
            "sma_20": _series(sma20, chart_points), "sma_50": _series(sma50, chart_points),
            "sma_200": _series(sma200, chart_points),
            "ema_12": _series(ema12, chart_points), "ema_26": _series(ema26, chart_points),
            "rsi_14": _series(rsi14, chart_points),
            "macd": _series(m["macd"], chart_points), "macd_signal": _series(m["signal"], chart_points),
            "macd_hist": _series(m["hist"], chart_points),
        }
        return AgentOutput(agent_name=self.name, ticker=ticker, status=status, metrics=metrics,
                           findings=findings, limitations=limitations,
                           artifacts={"trend": trend, "score": score, "signals": signals,
                                      "chart_data": chart,
                                      "last_price_date": df.index[-1].strftime("%Y-%m-%d")})
