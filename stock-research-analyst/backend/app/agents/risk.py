"""Risk Analysis Agent: market-risk metrics, financial-risk flags, cross-agent conflict
detection, missing/outdated-data checks and illustrative scenarios.
It surfaces disagreement between agents rather than smoothing it over."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from app.analysis import indicators as ind
from app.analysis.conflicts import detect_conflicts
from app.agents.common import guarded
from app.agents.schemas import AgentOutput, AgentStatus, Finding, Metric, utcnow

STALE_PRICE_DAYS = 7
STALE_NEWS_DAYS = 7
SCENARIO_HORIZON = 21   # trading days


def _mv(out: Optional[AgentOutput], key: str) -> Optional[float]:
    if out is None or key not in out.metrics:
        return None
    return out.metrics[key].value


class RiskAnalysisAgent:
    name = "risk"

    def run(self, ticker: str, prices: Optional[pd.DataFrame],
            fundamental: Optional[AgentOutput] = None, technical: Optional[AgentOutput] = None,
            news: Optional[AgentOutput] = None, now: Optional[datetime] = None) -> AgentOutput:
        return guarded(self.name, ticker,
                       lambda: self._analyze(ticker, prices, fundamental, technical, news, now or utcnow()))

    def _analyze(self, ticker, prices, fundamental, technical, news, now) -> AgentOutput:
        metrics: dict[str, Metric] = {}
        findings: list[Finding] = []
        limitations: list[str] = [
            "Sector-specific and macro risks are not assessed: no sector/economic data source is integrated.",
            "Scenarios are illustrative extrapolations of historical data, not forecasts.",
        ]
        artifacts: dict = {"conflicts": [], "missing_or_outdated": [], "scenarios": []}
        partial = False

        def add(text, sev="info", kind="calculated", ev=()):
            findings.append(Finding(statement=text, kind=kind, severity=sev, evidence=list(ev)))

        # ---- market risk from prices --------------------------------------
        close = None
        if prices is not None:
            p = prices.copy(); p.columns = [str(c).lower() for c in p.columns]
            if "close" in p:
                p.index = pd.to_datetime(p.index)
                if p.index.tz is not None:
                    p.index = p.index.tz_localize(None)
                close = p["close"].dropna().astype(float)
                close = close[~close.index.duplicated(keep="last")].sort_index()
        if close is None or len(close) < 30:
            partial = True
            limitations.append("Fewer than 30 price observations: market-risk metrics not computed.")
            artifacts["missing_or_outdated"].append("price history")
        else:
            vol = ind.historical_volatility(close)
            dd = ind.max_drawdown(close)
            var95 = ind.historical_var(close, 0.95)
            metrics["hist_vol_annualized"] = Metric(name="hist_vol_annualized", value=vol, unit="ratio")
            metrics["max_drawdown"] = Metric(name="max_drawdown", value=dd["max_drawdown"], unit="ratio",
                                             note=f"Peak {dd['peak_date']:%Y-%m-%d} to trough {dd['trough_date']:%Y-%m-%d}; "
                                                  f"{'recovered' if dd['recovered'] else 'not yet recovered'}.")
            metrics["var_95_1d"] = Metric(name="var_95_1d", value=var95, unit="ratio",
                                          note="Historical 1-day 95% VaR (loss fraction).")
            add(f"Annualised historical volatility is {vol:.1%}.", "high" if vol > 0.5 else "medium" if vol > 0.3 else "low", ev=["hist_vol_annualized"])
            add(f"Maximum drawdown over the period was {dd['max_drawdown']:.1%} "
                f"({'recovered' if dd['recovered'] else 'not yet recovered'}).",
                "high" if dd["max_drawdown"] < -0.4 else "medium" if dd["max_drawdown"] < -0.2 else "low", ev=["max_drawdown"])
            if var95 is not None:
                add(f"On 5% of historical days the stock lost at least {var95:.1%} in a day (1-day 95% historical VaR).", "info", ev=["var_95_1d"])
            last_dt = close.index[-1].to_pydatetime().replace(tzinfo=now.tzinfo)
            if now - last_dt > timedelta(days=STALE_PRICE_DAYS):
                artifacts["missing_or_outdated"].append(f"price data (last observation {last_dt:%Y-%m-%d})")
            rng = ind.rolling_return_range(close, SCENARIO_HORIZON)
            if rng and len(close) >= 60:
                sigma_h = ind.historical_volatility(close, annualize=False) * np.sqrt(SCENARIO_HORIZON)
                artifacts["scenarios"] = [
                    {"name": "Worst historical 21-day window repeats", "return": rng[0]},
                    {"name": "Best historical 21-day window repeats", "return": rng[1]},
                    {"name": "-1 sigma move over 21 days (zero drift)", "return": float(np.exp(-sigma_h) - 1)},
                    {"name": "+1 sigma move over 21 days (zero drift)", "return": float(np.exp(sigma_h) - 1)},
                ]

        # ---- financial risks ---------------------------------------------
        de, ic, cr, nm = (_mv(fundamental, k) for k in ("debt_to_equity", "interest_coverage", "current_ratio", "net_margin"))
        if de is not None and de > 2:
            add(f"Financial risk: elevated leverage (debt-to-equity {de:.2f}x).", "medium", ev=["debt_to_equity"])
        if ic is not None and ic < 3:
            add(f"Financial risk: thin interest coverage ({ic:.1f}x).", "medium", ev=["interest_coverage"])
        if cr is not None and cr < 1:
            add(f"Financial risk: current ratio below 1 ({cr:.2f}).", "medium", ev=["current_ratio"])
        if nm is not None and nm < 0:
            add("Financial risk: the company is loss-making (negative net margin).", "high", ev=["net_margin"])

        # ---- cross-agent conflicts ----------------------------------------
        trend = technical.artifacts.get("trend") if technical and technical.status != AgentStatus.FAILED else None
        ni_g = _mv(fundamental, "net_income_growth_yoy")
        net_sent = _mv(news, "net_sentiment")
        conflicts = artifacts["conflicts"]
        conflicts.extend(c["statement"] for c in detect_conflicts(technical, fundamental, news))
        for c in conflicts:
            add(c, "medium", kind="interpretation")
        if not conflicts and sum(x is not None for x in (trend, ni_g, net_sent)) >= 2:
            add("No direct conflicts were detected between the available agent findings.", "info", kind="interpretation")

        # ---- missing / outdated information --------------------------------
        for label, out in (("fundamental", fundamental), ("technical", technical), ("news", news)):
            if out is None:
                artifacts["missing_or_outdated"].append(f"{label} analysis (not run)"); partial = True
            elif out.status in (AgentStatus.FAILED, AgentStatus.UNAVAILABLE):
                artifacts["missing_or_outdated"].append(f"{label} analysis ({out.status.value}: {out.error})"); partial = True
            elif out.status == AgentStatus.PARTIAL:
                artifacts["missing_or_outdated"].append(f"{label} analysis is partial: see its limitations")
        fy = fundamental.artifacts.get("latest_fiscal_year") if fundamental else None
        if fy is not None and fy < now.year - 2:
            artifacts["missing_or_outdated"].append(f"financial statements (latest FY{fy})")
        newest = news.artifacts.get("newest_article") if news else None
        if newest and now - datetime.fromisoformat(newest) > timedelta(days=STALE_NEWS_DAYS):
            artifacts["missing_or_outdated"].append(f"news (newest article {newest[:10]})")
        for m in artifacts["missing_or_outdated"]:
            add(f"Missing or outdated: {m}.", "medium", kind="fact")
        if artifacts["missing_or_outdated"]:
            limitations.append("Conclusions are weaker where inputs are missing or outdated (see findings).")

        return AgentOutput(agent_name=self.name, ticker=ticker, status=AgentStatus.PARTIAL if partial else AgentStatus.SUCCESS,
                           metrics=metrics, findings=findings, limitations=limitations, artifacts=artifacts)
