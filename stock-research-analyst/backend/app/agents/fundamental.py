"""Fundamental Analysis Agent: ratios, growth, historical comparison, peer comparison
and data-quality checks. Deterministic; nothing is imputed when data is missing."""
from __future__ import annotations

import statistics
from typing import Optional

from app.analysis import ratios as R
from app.agents.common import failed, guarded
from app.agents.schemas import (AgentOutput, AgentStatus, FinancialPeriod, FinancialSnapshot,
                         Finding, Metric)

KEY_FIELDS = ["revenue", "net_income", "operating_income", "total_equity", "total_debt",
              "total_assets", "current_assets", "current_liabilities", "interest_expense"]

# Banks, insurers and other financial companies do not report operating income or a current / non-current
# balance sheet, so ratios built on those do not apply to them. Treat that as "not applicable", never as missing data.
FINANCIAL_SECTORS = {"financial services", "financials", "financial"}
NOT_REPORTED_BY_FINANCIALS = ("operating_income", "current_assets", "current_liabilities", "interest_expense")
NOT_APPLICABLE_FOR_FINANCIALS = ("debt_to_equity", "current_ratio", "interest_coverage")
FINANCIAL_NOTE = "Not applicable to banks and other financial companies."


def is_financial_company(snap: FinancialSnapshot) -> bool:
    return (snap.sector or "").strip().lower() in FINANCIAL_SECTORS


# Interpretation thresholds (rules of thumb, not universal truths; sector matters).
HIGH_LEVERAGE = 2.0
WEAK_COVERAGE = 3.0
LOW_LIQUIDITY = 1.0


def _m(name, value, unit="ratio", kind="calculated", note=None) -> Metric:
    return Metric(name=name, value=value, unit=unit, kind=kind, note=note)


def compute_ratios(cur: FinancialPeriod, prev: Optional[FinancialPeriod],
                   price: Optional[float], financial: bool = False) -> dict[str, Metric]:
    """All metrics for the latest period. `prev` must be the immediately preceding year."""
    out: dict[str, Metric] = {}
    eps, eps_note = cur.eps, None
    if eps is None and cur.net_income is not None and cur.shares_outstanding:
        eps, eps_note = cur.net_income / cur.shares_outstanding, "EPS derived as net income / shares outstanding."

    out["revenue"] = _m("revenue", cur.revenue, "currency", "reported")
    out["net_income"] = _m("net_income", cur.net_income, "currency", "reported")
    out["eps"] = _m("eps", eps, "currency", "reported" if cur.eps is not None else "calculated", eps_note)
    out["net_margin"] = _m("net_margin", R.margin(cur.net_income, cur.revenue))
    out["operating_margin"] = _m("operating_margin", R.margin(cur.operating_income, cur.revenue))
    out["revenue_growth_yoy"] = _m("revenue_growth_yoy", R.growth_rate(cur.revenue, prev.revenue if prev else None),
                                   note=None if prev else "No consecutive prior year available.")
    out["net_income_growth_yoy"] = _m("net_income_growth_yoy",
                                      R.growth_rate(cur.net_income, prev.net_income if prev else None),
                                      note="Undefined when prior-year net income <= 0." if prev else "No consecutive prior year available.")
    prior_eq = prev.total_equity if prev else None
    out["roe"] = _m("roe", R.roe(cur.net_income, cur.total_equity, prior_eq),
                    note="Average equity." if prior_eq is not None else "Ending equity (no prior year).")
    out["debt_to_equity"] = _m("debt_to_equity", R.debt_to_equity(cur.total_debt, cur.total_equity), "x")
    out["current_ratio"] = _m("current_ratio", R.current_ratio(cur.current_assets, cur.current_liabilities), "x")
    out["interest_coverage"] = _m("interest_coverage", R.interest_coverage(cur.operating_income, cur.interest_expense), "x")
    pe = R.pe_ratio(price, eps)
    out["pe"] = _m("pe", pe, "x", note=None if pe is not None else
                   ("EPS is zero/negative - P/E not meaningful." if eps is not None and eps <= 0 else "Price or EPS unavailable."))
    out["pb"] = _m("pb", R.pb_ratio(price, cur.total_equity, cur.shares_outstanding), "x")
    if financial:
        for key in NOT_APPLICABLE_FOR_FINANCIALS:      # leverage, liquidity and coverage mean something else for a bank
            out[key] = _m(key, None, "x", note=FINANCIAL_NOTE)
        if out["operating_margin"].value is None:
            out["operating_margin"] = _m("operating_margin", None, note=FINANCIAL_NOTE)
    return out


def data_quality_issues(periods: list[FinancialPeriod], financial: bool = False) -> list[str]:
    issues: list[str] = []
    cur = periods[-1]
    expected = [f for f in KEY_FIELDS if not (financial and f in NOT_REPORTED_BY_FINANCIALS)]
    missing = [f for f in expected if getattr(cur, f) is None]
    if missing:
        issues.append(f"Latest fiscal year ({cur.fiscal_year}) is missing: {', '.join(missing)}.")
    years = [p.fiscal_year for p in periods]
    if len(set(years)) != len(years):
        issues.append("Duplicate fiscal years in the statement data.")
    if any(b - a != 1 for a, b in zip(years, years[1:])):
        issues.append("Fiscal years are not consecutive; growth rates use consecutive years only.")
    for p in periods:
        if p.revenue is not None and p.revenue < 0:
            issues.append(f"FY{p.fiscal_year}: negative revenue.")
        if p.total_equity is not None and p.total_equity <= 0:
            issues.append(f"FY{p.fiscal_year}: non-positive equity (ROE, D/E, P/B not meaningful).")
        if None not in (p.total_debt, p.total_assets) and p.total_debt > p.total_assets:
            issues.append(f"FY{p.fiscal_year}: total debt exceeds total assets (check data).")
        if None not in (p.eps, p.shares_outstanding, p.net_income) and p.net_income:
            implied = p.eps * p.shares_outstanding
            if abs(implied - p.net_income) / abs(p.net_income) > 0.25:
                issues.append(f"FY{p.fiscal_year}: EPS x shares differs from net income by >25% (dilution or data error).")
    return issues


class FundamentalAnalysisAgent:
    name = "fundamental"

    def run(self, snapshot: FinancialSnapshot,
            peers: Optional[list[FinancialSnapshot]] = None) -> AgentOutput:
        return guarded(self.name, snapshot.ticker, lambda: self._analyze(snapshot, peers or []))

    @staticmethod
    def _latest_pair(snap: FinancialSnapshot):
        has_data = lambda p: any(getattr(p, f) is not None for f in KEY_FIELDS + ["eps"])  # noqa: E731
        ps = sorted((p for p in snap.periods if has_data(p)), key=lambda p: p.fiscal_year)
        if not ps:
            return None, None, ps
        cur = ps[-1]
        prev = ps[-2] if len(ps) > 1 and ps[-2].fiscal_year == cur.fiscal_year - 1 else None
        return cur, prev, ps

    def _analyze(self, snap: FinancialSnapshot, peers: list[FinancialSnapshot]) -> AgentOutput:
        cur, prev, periods = self._latest_pair(snap)
        if cur is None:
            return failed(self.name, snap.ticker, "No financial statement data available.",
                          status=AgentStatus.UNAVAILABLE,
                          limitations=["Fundamental analysis could not be performed; no data was inferred."])
        price, currency_note = snap.price, None
        if price is not None and snap.currency and snap.price_currency and snap.currency != snap.price_currency:
            price = None
            currency_note = (f"Price is quoted in {snap.price_currency} but statements are in {snap.currency}: "
                             "P/E and P/B were not computed to avoid mixing currencies.")
        financial = is_financial_company(snap)
        metrics = compute_ratios(cur, prev, price, financial)
        issues = data_quality_issues(periods, financial)
        v = lambda k: metrics[k].value  # noqa: E731
        findings: list[Finding] = []

        def add(text, sev="info", ev=(), kind="calculated"):
            findings.append(Finding(statement=text, kind=kind, severity=sev, evidence=list(ev)))

        if v("revenue_growth_yoy") is not None:
            g = v("revenue_growth_yoy")
            add(f"Revenue {'grew' if g >= 0 else 'declined'} {abs(g):.1%} year over year (FY{cur.fiscal_year}).",
                "info" if g >= 0 else "medium", ["revenue_growth_yoy"])
        if v("net_margin") is not None:
            nm = v("net_margin")
            add(f"Net margin is {nm:.1%}" + (" (loss-making)." if nm < 0 else "."),
                "high" if nm < 0 else "info", ["net_margin"])
        if v("net_income_growth_yoy") is not None and v("net_income_growth_yoy") < 0:
            add(f"Net income fell {abs(v('net_income_growth_yoy')):.1%} year over year (declining profitability).",
                "medium", ["net_income_growth_yoy"])
        elif prev and prev.net_income is not None and prev.net_income > 0 and cur.net_income is not None and cur.net_income < 0:
            add("Net income swung from profit to loss year over year.", "high", ["net_income"])
        if v("roe") is not None:
            add(f"Return on equity is {v('roe'):.1%}.", "info", ["roe"])
        # (leverage, coverage and liquidity findings only exist when those metrics have values; banks have none)
        if v("debt_to_equity") is not None and v("debt_to_equity") > HIGH_LEVERAGE:
            add(f"Debt-to-equity of {v('debt_to_equity'):.2f}x is above {HIGH_LEVERAGE:.1f}x (elevated leverage; norms vary by sector).",
                "medium", ["debt_to_equity"])
        if v("interest_coverage") is not None and v("interest_coverage") < WEAK_COVERAGE:
            add(f"Interest coverage of {v('interest_coverage'):.1f}x is below {WEAK_COVERAGE:.0f}x.", "medium", ["interest_coverage"])
        if v("current_ratio") is not None and v("current_ratio") < LOW_LIQUIDITY:
            add(f"Current ratio of {v('current_ratio'):.2f} is below 1 (current liabilities exceed current assets).",
                "medium", ["current_ratio"])

        # historical comparison
        hist = []
        for i, p in enumerate(periods):
            pv = periods[i - 1] if i and periods[i - 1].fiscal_year == p.fiscal_year - 1 else None
            hist.append({"fiscal_year": p.fiscal_year, "revenue": p.revenue, "net_income": p.net_income,
                         "net_margin": R.margin(p.net_income, p.revenue),
                         "revenue_growth_yoy": R.growth_rate(p.revenue, pv.revenue if pv else None)})
        if len(periods) >= 3 and periods[-1].fiscal_year - periods[0].fiscal_year == len(periods) - 1:
            c = R.cagr(periods[0].revenue, periods[-1].revenue, len(periods) - 1)
            metrics["revenue_cagr"] = _m("revenue_cagr", c, note=f"FY{periods[0].fiscal_year} to FY{periods[-1].fiscal_year}" if c is not None
                                         else "Needs revenue in both the first and last year.")
            if c is not None:
                add(f"Revenue CAGR was {c:.1%} over FY{periods[0].fiscal_year}-FY{periods[-1].fiscal_year}.", "info", ["revenue_cagr"])

        limitations = list(issues)
        if financial:
            limitations.append("This is a financial company, so industrial ratios (current ratio, interest coverage, debt to equity) "
                               "are not applicable and were skipped. Bank-specific measures such as net interest margin, capital "
                               "adequacy and non-performing assets are not included.")
        dropped = sorted({p.fiscal_year for p in snap.periods} - {p.fiscal_year for p in periods})
        if dropped:
            limitations.append("Fiscal year(s) with no reported data were ignored: " + ", ".join(f"FY{y}" for y in dropped) + ".")
        peer_note = self._peer_comparison(metrics, findings, peers)
        if peer_note:
            limitations.append(peer_note)
        if currency_note:
            limitations.append(currency_note)
        elif snap.price is None:
            limitations.append("No current price supplied: P/E and P/B unavailable.")
        elif snap.price_date:
            limitations.append(f"Valuation ratios use the price as of {snap.price_date} against FY{cur.fiscal_year} fundamentals.")
        expected = ("net_margin", "roe", "pe", "pb") if financial else ("net_margin", "roe", "debt_to_equity", "pe", "pb")
        unavailable = [k for k in expected if v(k) is None]
        status = AgentStatus.PARTIAL if (unavailable or issues) else AgentStatus.SUCCESS
        return AgentOutput(agent_name=self.name, ticker=snap.ticker, status=status, metrics=metrics,
                           findings=findings, sources=[snap.source] if snap.source else [],
                           limitations=limitations,
                           artifacts={"history": hist, "latest_fiscal_year": cur.fiscal_year,
                                      "currency": snap.currency, "unavailable_metrics": unavailable,
                                      "financial_company": financial, "sector": snap.sector})

    @staticmethod
    def _peer_comparison(metrics, findings, peers) -> Optional[str]:
        if not peers:
            return "No peer data supplied: peer comparison not performed."
        samples: dict[str, list[float]] = {k: [] for k in ("pe", "pb", "roe", "net_margin", "debt_to_equity")}
        used = 0
        for p in peers:
            cur, prev, _ = FundamentalAnalysisAgent._latest_pair(p)
            if cur is None:
                continue
            used += 1
            pm = compute_ratios(cur, prev, p.price, is_financial_company(p))
            for k in samples:
                if pm[k].value is not None:
                    samples[k].append(pm[k].value)
        for k, vals in samples.items():
            if len(vals) >= 2:
                med = statistics.median(vals)
                metrics[f"peer_median_{k}"] = _m(f"peer_median_{k}", med, metrics[k].unit,
                                                 note=f"Median of {len(vals)} peers.")
                own = metrics[k].value
                if own is not None:
                    rel = "above" if own > med else "below"
                    findings.append(Finding(statement=f"{k} ({own:.3g}) is {rel} the peer median ({med:.3g}).",
                                            kind="calculated", severity="info", evidence=[k, f"peer_median_{k}"]))
        return f"Peer comparison based on {used} peer(s); small samples and differing accounting standards limit comparability."
