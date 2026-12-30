"""Explain report findings from what the report already stores. No LLM, nothing inferred.

Applied when a report is read, so reports saved earlier are explained too and no document changes.
"""
from __future__ import annotations

from app.evaluation.citations import finding_evidence

# Formulae as implemented in analysis/indicators.py, analysis/ratios.py and the agents.
FORMULAE = {
    "sma_20": "Mean of the last 20 closing prices.", "sma_50": "Mean of the last 50 closing prices.",
    "sma_200": "Mean of the last 200 closing prices.",
    "ema_12": "Exponential average, alpha = 2/13.", "ema_26": "Exponential average, alpha = 2/27.",
    "rsi_14": "100 - 100 / (1 + average gain / average loss), 14 periods, Wilder smoothing.",
    "macd": "EMA(12) - EMA(26).", "macd_signal": "9-period EMA of MACD.", "macd_hist": "MACD - signal.",
    "hist_vol_annualized": "Sample standard deviation of daily log returns x sqrt(252).",
    "max_drawdown": "Lowest value of price / running peak - 1.",
    "var_95_1d": "Loss at the 5th percentile of daily returns.",
    "net_margin": "Net income / revenue.", "operating_margin": "Operating income / revenue.",
    "roe": "Net income / average equity (ending equity if the prior year is missing).",
    "debt_to_equity": "Total debt / total equity.", "current_ratio": "Current assets / current liabilities.",
    "interest_coverage": "Operating income / interest expense.", "pe": "Share price / earnings per share.",
    "pb": "Share price / book value per share.",
    "revenue_growth_yoy": "(This year - last year) / last year.",
    "net_income_growth_yoy": "(This year - last year) / last year.",
    "net_sentiment": "(Positive - negative) / total articles.",
}
SOURCE_TYPES = {"technical": ("market_data",), "risk": ("market_data",), "news": ("news",),
                "fundamental": ("financial_statement", "market_data")}
BASIS = {"fact": "Taken from retrieved data.", "calculated": "Calculated from retrieved data.",
         "interpretation": "A rule-based reading of the data, not a fact."}


def _check(section: dict, item: dict, every_metric: list[dict]) -> str:
    """Reuses the evaluation page's evidence check on a single finding."""
    probe = {**section, "planned": True, "metrics": every_metric + section.get("metrics", []),
             "items": [{**item, "kind": "calculated"}]}
    res = finding_evidence({"sections": [probe]})
    if not res["findings_with_evidence"]:
        return "no_evidence"
    if res["broken_evidence_links"]:
        return "missing_metric"
    if res["findings_numerically_consistent"]:
        return "numbers_match"
    return "numbers_unmatched" if res["findings_checked_for_consistency"] else "not_checked"


def add_explanations(report: dict) -> dict:
    """A copy of the report in which every finding has an extra `explanation` field."""
    sections = report.get("sections", [])
    every = [m for s in sections for m in s.get("metrics", [])]
    out = []
    for s in sections:
        metrics = {m["name"]: m for m in every + s.get("metrics", [])}
        sources = [x for x in report.get("sources", []) if x.get("type") in SOURCE_TYPES.get(s.get("id"), ())]
        conflicts = [c["statement"] for c in report.get("conflicts", []) if s.get("id") in c.get("agents", [])]
        items = []
        for item in s.get("items", []):
            names = item.get("evidence") or []
            basis = ("Written by a language model." if item.get("text", "").startswith("AI summary:")
                     else BASIS.get(item.get("kind"), BASIS["interpretation"]))
            items.append({**item, "explanation": {
                "basis": basis, "check": _check(s, item, every),
                "metrics": [{"name": n, "label": metrics[n].get("label", n), "value": metrics[n].get("value"),
                             "note": metrics[n].get("note"), "formula": FORMULAE.get(n)} for n in names if n in metrics],
                "missing": [n for n in names if n not in metrics],
                "sources": sources[:5], "conflicts": conflicts,
                "generated_at": report.get("generated_at"),
            }})
        out.append({**s, "items": items})
    return {**report, "sections": out}
