"""Report Generation Agent: combines the agents' findings into one structured, citable report.

The report keeps three kinds of statement apart (the brief requires this):
  fact            reported data (statement figures, article headlines, price history)
  calculated      numbers computed by the tested analysis code
  interpretation  rule-based or AI-written reading of those numbers

The only AI-written text is the executive summary, and only when an LLM is configured. It is
checked by `guard.check_llm_text`; if the check fails, the template summary is used instead.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

from app.agents.schemas import AgentOutput, AgentStatus
from app.llm import LLMClient, LLMError
from app.supervisor.guard import check_llm_text

DISCLAIMER = "This is a research aid, not investment advice. Indicators and ratios describe the past; interpretations may be wrong."
SECTION_ORDER = ("fundamental", "technical", "news", "risk")
SECTION_TITLES = {"fundamental": "Fundamental analysis", "technical": "Technical analysis",
                  "news": "News and sentiment", "risk": "Risk assessment"}
LABELS = {
    "revenue": "Revenue", "net_income": "Net income", "eps": "EPS", "net_margin": "Net margin", "operating_margin": "Operating margin",
    "roe": "Return on equity", "revenue_growth_yoy": "Revenue growth (YoY)", "net_income_growth_yoy": "Net income growth (YoY)",
    "revenue_cagr": "Revenue CAGR", "debt_to_equity": "Debt / equity", "current_ratio": "Current ratio", "interest_coverage": "Interest coverage",
    "pe": "P/E", "pb": "P/B", "last_close": "Last close", "rsi_14": "RSI (14)", "sma_20": "SMA 20", "sma_50": "SMA 50", "sma_200": "SMA 200",
    "ema_12": "EMA 12", "ema_26": "EMA 26", "macd": "MACD", "macd_signal": "MACD signal", "macd_hist": "MACD histogram",
    "hist_vol_annualized": "Volatility (annualised)", "hist_vol_20d_annualized": "Volatility, last 20 days",
    "max_drawdown": "Maximum drawdown", "var_95_1d": "1-day VaR (95%)", "article_count": "Articles", "positive_share": "Positive share",
    "negative_share": "Negative share", "neutral_share": "Neutral share", "net_sentiment": "Net sentiment",
}
_OK = (AgentStatus.SUCCESS, AgentStatus.PARTIAL)


# ----------------------------------------------------------------------------- formatting
def compact(v: float) -> str:
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= limit:
            return f"{v / limit:.2f}{suffix}"
    return f"{v:,.2f}".rstrip("0").rstrip(".") if v != int(v) else f"{int(v)}"


def format_metric(m, currency: Optional[str] = None) -> str:
    if m is None or m.value is None or (isinstance(m.value, float) and not math.isfinite(m.value)):
        return "n/a"
    v, unit = m.value, m.unit
    if unit == "ratio":
        return f"{v * 100:.1f}%"
    if unit == "x":
        return f"{v:.2f}x"
    if unit == "currency":
        return f"{compact(v)}{' ' + currency if currency else ''}"
    if unit == "index":
        return f"{v:.1f}"
    if unit == "count":
        return str(int(round(v)))
    if unit == "price":
        return f"{v:,.2f}"
    return f"{v:g}"


def sentiment_word(net: Optional[float], pos: float = 0.0, neg: float = 0.0) -> str:
    if net is None:
        return "unknown"
    if net > 0.2:
        return "positive"
    if net < -0.2:
        return "negative"
    return "mixed" if pos >= 0.25 and neg >= 0.25 else "neutral"


def _val(out: Optional[AgentOutput], key: str) -> Optional[float]:
    return out.metrics[key].value if out and key in out.metrics else None


def _fmt(out: Optional[AgentOutput], key: str, currency=None) -> str:
    return format_metric(out.metrics.get(key), currency) if out else "n/a"


# ----------------------------------------------------------------------------- summary
def template_summary(results: dict, conflicts: list[dict], gaps: list[str], plan: list[str]) -> str:
    tech, fund, news, risk = (results.get(k) for k in ("technical", "fundamental", "news", "risk"))
    parts: list[str] = []
    if tech and tech.status in _OK and tech.artifacts.get("trend"):
        trend = tech.artifacts["trend"].replace("_", " ")
        rsi = _val(tech, "rsi_14")
        parts.append(f"Technical indicators show a {trend} trend" + (f", with an RSI of {rsi:.1f}." if rsi is not None else "."))
    if fund and fund.status in _OK:
        g, margin, pe = _val(fund, "revenue_growth_yoy"), _val(fund, "net_margin"), _val(fund, "pe")
        bits = []
        if g is not None:
            bits.append(f"revenue {'grew' if g >= 0 else 'declined'} {abs(g) * 100:.1f}% year over year")
        if margin is not None:
            bits.append(f"the net margin is {margin * 100:.1f}%")
        if pe is not None:
            bits.append(f"the P/E ratio is {pe:.2f}x")
        if bits:
            parts.append("On fundamentals, " + ", ".join(bits) + ".")
    if news and news.status in _OK and _val(news, "article_count"):
        word = sentiment_word(_val(news, "net_sentiment"), _val(news, "positive_share") or 0, _val(news, "negative_share") or 0)
        parts.append(f"Recent news coverage ({int(_val(news, 'article_count'))} articles) is {word}.")
    if risk and risk.status in _OK and _val(risk, "hist_vol_annualized") is not None:
        s = f"Annualised volatility is {_fmt(risk, 'hist_vol_annualized')}"
        if _val(risk, "max_drawdown") is not None:
            s += f" and the maximum drawdown over the period was {_fmt(risk, 'max_drawdown')}"
        parts.append(s + ".")
    if conflicts:
        parts.append("The analyses disagree: " + " ".join(c["statement"] for c in conflicts))
    elif sum(1 for a in plan if results.get(a) and results[a].status in _OK) >= 2:
        parts.append("No direct conflicts were detected between the analyses.")
    if gaps:
        parts.append(f"{len(gaps)} input(s) were missing or incomplete, which weakens the conclusions: " + "; ".join(gaps[:2]) + ("." if len(gaps) <= 2 else "; and more."))
    return " ".join(parts) or "No analysis completed, so there is nothing to summarise."


def facts_text(company: str, ticker: str, sections: list[dict], conflicts: list[dict], gaps: list[str]) -> str:
    """The only information the LLM receives, and the reference its numbers are checked against."""
    lines = [f"Company: {company} ({ticker})"]
    for s in sections:
        if not s["planned"]:
            continue
        lines.append(f"\n{s['title']} (status: {s['status']})")
        lines += [f"- {m['label']}: {m['value']}" for m in s["metrics"]]
        lines += [f"- {i['text']}" for i in s["items"]]
    lines.append("\nConflicts between analyses: " + ("; ".join(c["statement"] for c in conflicts) or "none detected"))
    lines.append("Missing or incomplete inputs: " + ("; ".join(gaps) or "none"))
    return "\n".join(lines)


SUMMARY_SYSTEM = (
    "You write the executive summary of a stock research report. Use ONLY the facts provided. Never invent, "
    "round differently or alter a number. Do not give investment advice and never recommend buying or selling. "
    "State any conflicts between analyses and any missing data. Write 3 to 5 sentences of plain prose, no lists."
)


def compose_summary(facts: str, template: str, llm: Optional[LLMClient], usage: Optional[dict]) -> dict:
    """Template text by default; AI-written text only if configured AND it passes the guard."""
    base = {"text": template, "generated_by": "template", "kind": "interpretation", "model": None, "rejected_reason": None}
    if llm is None:
        return base
    try:
        res = llm.complete(SUMMARY_SYSTEM, facts, max_tokens=400)
    except LLMError as exc:
        return {**base, "rejected_reason": f"the model could not be reached ({exc})"}
    if usage is not None:
        usage["calls"] += 1
        usage["input_tokens"] += res.input_tokens
        usage["output_tokens"] += res.output_tokens
        usage["used_for"].append("summary")
    ok, reason = check_llm_text(res.text, facts)
    if not ok:
        return {**base, "rejected_reason": reason}
    return {**base, "text": res.text.strip(), "generated_by": "llm", "model": res.model}


# ----------------------------------------------------------------------------- report
def _section(agent: str, out: Optional[AgentOutput], planned: bool, currency: Optional[str]) -> dict:
    sec = {"id": agent, "title": SECTION_TITLES[agent], "planned": planned, "status": "not_requested",
           "error": None, "metrics": [], "items": [], "articles": []}
    if not planned:
        return sec
    if out is None:
        return {**sec, "status": "not_run"}
    sec.update(status=out.status.value, error=out.error)
    sec["metrics"] = [{"name": k, "label": LABELS.get(k, k.replace("_", " ")), "value": format_metric(m, currency),
                       "value_raw": m.value, "unit": m.unit, "kind": m.kind, "note": m.note}
                      for k, m in out.metrics.items() if m.value is not None]
    # `evidence` is which metrics a finding is calculated from (see Finding.evidence); evaluation/citations.py
    # uses it to check that a finding's numbers actually match the metric it claims to be citing.
    sec["items"] = [{"text": f.statement, "kind": f.kind, "severity": f.severity, "evidence": list(f.evidence)}
                    for f in out.findings]
    if agent == "news":
        sec["articles"] = [{k: it.get(k) for k in ("title", "url", "source", "published_at", "sentiment", "events")}
                           for it in out.artifacts.get("items", [])]
    return sec


def build_report(*, task: dict, question: str, plan: list[str], plan_source: str, plan_reason: str,
                 results: dict[str, AgentOutput], conflicts: list[dict], validation: dict[str, list[dict]],
                 context: dict, llm: Optional[LLMClient] = None, llm_usage: Optional[dict] = None,
                 generated_at: Optional[datetime] = None) -> dict:
    currency = context.get("currency")
    company = context.get("company") or task["ticker"]
    sections = [_section(a, results.get(a), a in plan, currency) for a in SECTION_ORDER]

    gaps: list[str] = []
    risk = results.get("risk")
    if risk:
        gaps += list(risk.artifacts.get("missing_or_outdated", []))
    for a in plan:
        out = results.get(a)
        if out is None:
            gaps.append(f"{a} analysis (not run)")
        elif out.status in (AgentStatus.FAILED, AgentStatus.UNAVAILABLE):
            gaps.append(f"{a} analysis ({out.status.value}: {out.error})")
    gaps = list(dict.fromkeys(gaps))

    limitations = list(dict.fromkeys(l for a in plan if results.get(a) for l in results[a].limitations))
    skipped = [a for a in SECTION_ORDER if a not in plan]
    if skipped:
        limitations.append("Not part of this research plan: " + ", ".join(skipped) + ".")
    for agent, issues in validation.items():
        limitations += [f"{agent}: {i['message']}" for i in issues if i["severity"] == "error"]

    sources = []
    if context.get("price_source"):
        sources.append(context["price_source"])
    for a in plan:
        for s in (results[a].sources if results.get(a) else []):
            sources.append({"type": s.source_type, "title": s.title, "url": s.url,
                            "published_at": s.published_at.isoformat() if s.published_at else None,
                            "retrieved_at": s.retrieved_at.isoformat() if s.retrieved_at else None})
    seen, unique_sources = set(), []
    for s in sources:
        key = (s.get("url"), s["title"])
        if key not in seen:
            seen.add(key)
            unique_sources.append(s)

    done = [a for a in plan if results.get(a) and results[a].status in _OK]
    template = template_summary(results, conflicts, gaps, plan)
    facts = facts_text(company, task["ticker"], sections, conflicts, gaps)
    summary = compose_summary(facts, template, llm, llm_usage)

    report = {
        "title": f"Research report: {company} ({task['ticker']}) | MarketPulse",
        "ticker": task["ticker"], "company": company, "market": task["market"], "period": task["requested_period"],
        "question": question or None, "generated_at": (generated_at or datetime.now(timezone.utc)).isoformat(),
        "plan": {"agents": plan, "source": plan_source, "reason": plan_reason},
        "executive_summary": summary,
        "overview": context.get("overview", []),
        "sections": sections,
        "conflicts": conflicts,
        "gaps": gaps,
        "sources": unique_sources,
        "limitations": limitations,
        "completeness": {"planned": len(plan), "completed": len(done),
                         "failed": [a for a in plan if a not in done],
                         "score": round(len(done) / len(plan), 2) if plan else 0.0},
        "disclaimer": DISCLAIMER,
    }
    required = {"executive_summary", "overview", "sections", "conflicts", "sources", "limitations"}
    report["completeness"]["all_sections_present"] = required <= set(report) and len(report["sections"]) == len(SECTION_ORDER)
    return report


# ----------------------------------------------------------------------------- markdown
_KIND = {"fact": "Fact", "calculated": "Calculated", "interpretation": "Interpretation"}


def render_markdown(report: dict) -> str:
    L = [f"# {report['title']}", "",
         f"Generated {report['generated_at'][:16].replace('T', ' ')} UTC. {report['disclaimer']}", ""]
    if report.get("question"):
        L += [f"Research focus: {report['question']}", ""]
    plan = report["plan"]
    L += [f"Plan ({plan['source']}): {', '.join(plan['agents'])}. {plan['reason']}", ""]

    es = report["executive_summary"]
    label = "AI-written, checked against the data" if es["generated_by"] == "llm" else "rule-based summary"
    L += ["## Executive summary", "", f"[Interpretation, {label}]", "", es["text"], ""]
    if es.get("rejected_reason"):
        L += [f"Note: an AI-written summary was not used because {es['rejected_reason']}.", ""]

    L += ["## Company overview", ""] + [f"- {o['label']}: {o['value']}" for o in report["overview"]] + [""]
    L += ["Charts (price, drawdown, annual financials) are in the web report, and in its PDF when saved from the browser.", ""]
    for s in report["sections"]:
        L += [f"## {s['title']}", ""]
        if not s["planned"]:
            L += ["Not part of this research plan.", ""]
            continue
        L.append(f"Status: {s['status']}" + (f" ({s['error']})" if s["error"] else ""))
        L.append("")
        if s["metrics"]:
            L += ["| Metric | Value | Note |", "|---|---|---|"] + [f"| {m['label']} | {m['value']} | {m['note'] or ''} |" for m in s["metrics"]] + [""]
        L += [f"- [{_KIND.get(i['kind'], i['kind'])}] {i['text']}" for i in s["items"]]
        for a in s["articles"]:
            L.append(f"- {(a['published_at'] or '')[:10]} [{a['sentiment']}] [{a['title']}]({a['url']})" + (f" ({a['source']})" if a.get("source") else ""))
        L.append("")

    L += ["## Conflicting findings", ""]
    L += [f"- {c['statement']} ({' vs '.join(c['agents'])})" for c in report["conflicts"]] or ["None detected between the available analyses."]
    L += ["", "## Missing or outdated information", ""] + ([f"- {g}" for g in report["gaps"]] or ["None."])
    L += ["", "## Sources", ""]
    for s in report["sources"]:
        link = f"[{s['title']}]({s['url']})" if s.get("url") else s["title"]
        pub = f", published {s['published_at'][:10]}" if s.get("published_at") else ""
        L.append(f"- {link}{pub}, retrieved {(s.get('retrieved_at') or '')[:16].replace('T', ' ')} UTC")
    L += ["", "## Data limitations and uncertainty", ""] + ([f"- {l}" for l in report["limitations"]] or ["None recorded."])
    c = report["completeness"]
    L += ["", "## Report completeness", "", f"{c['completed']} of {c['planned']} planned analyses completed (score {c['score']})."
          + (f" Incomplete: {', '.join(c['failed'])}." if c["failed"] else ""), ""]
    return "\n".join(L)
