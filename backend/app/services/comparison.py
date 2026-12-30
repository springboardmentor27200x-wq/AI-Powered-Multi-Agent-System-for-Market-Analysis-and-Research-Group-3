"""Side-by-side view of saved reports. It recalculates nothing and ranks nothing as better or worse."""
from __future__ import annotations

from datetime import datetime

# Levels that depend on a company's share price or share count: showing them is fine, comparing is not.
PER_SHARE = {"eps", "close", "price", "sma_20", "sma_50", "sma_200", "ema_12", "ema_26", "macd", "macd_signal", "macd_hist"}
SECTIONS = ("fundamental", "technical", "risk", "news")


def profile(report: dict, fiscal_year: int | None) -> dict:
    metrics = {(s["id"], m["name"]): m for s in report.get("sections", []) for m in s.get("metrics", [])}
    money = [str(m.get("value", "")).split()[-1] for m in metrics.values() if m.get("unit") == "currency" and m.get("value_raw") is not None]
    currency = next((c for c in money if len(c) == 3 and c.isalpha()), None)
    return {"ticker": report.get("ticker"), "company": report.get("company"), "market": report.get("market"),
            "period": report.get("period"), "generated_at": report.get("generated_at"),
            "fiscal_year": fiscal_year, "currency": currency, "metrics": metrics}


def _date(p: dict):
    return datetime.fromisoformat(p["generated_at"]).date() if p["generated_at"] else None


def _warnings(section: str, ps: list[dict]) -> list[str]:
    out = []
    if section == "fundamental":
        if None in {p["fiscal_year"] for p in ps}:
            out.append("The fiscal year is not recorded for every company.")
        elif len({p["fiscal_year"] for p in ps}) > 1:
            out.append("Fiscal years differ: " + ", ".join(f"{p['ticker']} FY{p['fiscal_year']}" for p in ps) + ".")
        return out
    if len({p["period"] for p in ps}) > 1:
        out.append("The reports cover different analysis periods.")
    dates = [d for d in map(_date, ps) if d]
    if dates and (max(dates) - min(dates)).days > 7:
        out.append("The reports were generated more than a week apart.")
    return out


def compare(profiles: list[dict]) -> dict:
    sections = []
    for sid in SECTIONS:
        names = list(dict.fromkeys(n for p in profiles for s, n in p["metrics"] if s == sid))
        rows = []
        for name in names:
            cells = [p["metrics"].get((sid, name), {}) for p in profiles]
            values = [c.get("value_raw") for c in cells]
            unit = next((c.get("unit") for c in cells if c.get("unit")), "")
            reason = None
            if name in PER_SHARE or unit == "price":
                reason = "Depends on each company's share price or share count."
            elif unit == "currency" and len({p["currency"] for p, v in zip(profiles, values) if v is not None}) > 1:
                reason = "Reported in different currencies."
            known = [(v, p["ticker"], c.get("value")) for v, p, c in zip(values, profiles, cells) if isinstance(v, (int, float))]
            note = None
            if not reason and len(known) > 1:
                low, high = min(known), max(known)
                note = "Same value." if low[0] == high[0] else f"Highest: {high[1]} ({high[2]}). Lowest: {low[1]} ({low[2]})."
            rows.append({"name": name, "label": next((c["label"] for c in cells if c.get("label")), name),
                         "values": [{"display": c.get("value") if v is not None else None, "raw": v} for c, v in zip(cells, values)],
                         "comparable": reason is None, "reason": reason, "note": note})
        if rows:
            sections.append({"id": sid, "warnings": _warnings(sid, profiles), "rows": rows})
    keys = ("ticker", "company", "market", "period", "generated_at", "fiscal_year", "currency")
    return {"companies": [{k: p[k] for k in keys} for p in profiles], "sections": sections}
