import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Literal, Optional, TypedDict

import pandas as pd
from langgraph.graph import END, StateGraph
from pydantic import ValidationError

try:
    from google import genai
except ImportError:
    genai = None

from schemas import AGENT_SCHEMAS
from agents import (
    run_fundamental_agent,
    run_news_agent,
    run_risk_agent,
    run_technical_agent,
)

MAX_RETRIES = 2
REQUIRED_AGENTS = ("fundamental", "technical", "news", "risk")


class ResearchState(TypedDict):
    ticker: str
    symbol: str
    market: str
    period: str
    source_meta: Dict[str, Any]
    clean_rows: List[Dict[str, Any]]
    fundamental: Optional[Dict[str, Any]]
    technical: Optional[Dict[str, Any]]
    news: Optional[Dict[str, Any]]
    risk: Optional[Dict[str, Any]]
    retry_counts: Dict[str, int]
    errors: Dict[str, str]
    conflicts: List[str]
    source_documents: List[Dict[str, Any]]
    execution_trace: List[Dict[str, Any]]
    final_report: Optional[Dict[str, Any]]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _append_trace(state: ResearchState, node: str, action: str, detail: str) -> List[Dict[str, Any]]:
    trace = list(state.get("execution_trace") or [])
    trace.append({"timestamp": _utc_now_iso(), "node": node, "action": action, "detail": detail})
    return trace


def _extract_score(agent_out: Dict[str, Any]) -> int:
    if isinstance(agent_out.get("score"), (int, float)):
        return int(agent_out["score"])
    summary = str(agent_out.get("summary") or "")
    match = re.search(r"score\s*=\s*(-?\d+)", summary, re.IGNORECASE)
    if match:
        return int(match.group(1))
    label = str(agent_out.get("label") or "").lower()
    if label in {"strong", "uptrend", "bullish", "positive"}:
        return 2
    if label in {"weak", "downtrend", "bearish", "negative"}:
        return -2
    return 0


def _validate_agent_output(agent_name: str, res: Any) -> Dict[str, Any]:
    if not isinstance(res, dict):
        raise ValueError(f"{agent_name} agent did not return a dict")
    if res.get("status") == "failed" or res.get("label") == "error":
        raise ValueError(res.get("summary") or f"{agent_name} agent returned failed status")
    res.setdefault("status", "success")
    res.setdefault("metrics", {})
    res.setdefault("insights", [])
    res.setdefault("limitations", [])
    # Structured-output contract: the result must match the agent's Pydantic schema (schemas.py),
    # otherwise it is treated as a failure (retried, then marked "unavailable").
    try:
        return AGENT_SCHEMAS[agent_name].model_validate(res).model_dump()
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"]) or "output"
        raise ValueError(f"{agent_name} output failed schema validation at '{where}': {first['msg']}") from exc


def supervisor_plan_node(state: ResearchState) -> Dict[str, Any]:
    retries = state.get("retry_counts") or {agent: 0 for agent in REQUIRED_AGENTS}
    trace = _append_trace(state, "supervisor_plan", "PLAN_WORKFLOW",
                          f"Planned 4-agent research pipeline for {state['ticker']} ({state['market']}, {state['period']}).")
    return {"retry_counts": retries, "errors": state.get("errors") or {}, "conflicts": [],
            "source_documents": [], "execution_trace": trace}


def fundamental_node(state: ResearchState) -> Dict[str, Any]:
    retries = dict(state["retry_counts"]); errors = dict(state["errors"])
    attempt = retries.get("fundamental", 0) + 1
    try:
        raw = run_fundamental_agent(state["symbol"])
        res = _validate_agent_output("fundamental", raw)
        errors.pop("fundamental", None)
        trace = _append_trace(state, "fundamental_agent", "SUCCESS", f"label={res.get('label')} (attempt {attempt}/{MAX_RETRIES})")
        return {"fundamental": res, "errors": errors, "execution_trace": trace}
    except Exception as exc:
        retries["fundamental"] = attempt; errors["fundamental"] = str(exc)
        status = "unavailable" if attempt >= MAX_RETRIES else "failed"
        trace = _append_trace(state, "fundamental_agent", "ERROR", f"Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
        return {"fundamental": {"status": status, "label": "unavailable", "summary": f"Fundamental analysis unavailable: {exc}",
                                "metrics": {}, "insights": [], "limitations": ["Fundamental data could not be retrieved after bounded retries."]},
                "retry_counts": retries, "errors": errors, "execution_trace": trace}


def technical_node(state: ResearchState) -> Dict[str, Any]:
    retries = dict(state["retry_counts"]); errors = dict(state["errors"])
    attempt = retries.get("technical", 0) + 1
    try:
        df = pd.DataFrame(state["clean_rows"]).rename(
            columns={"date": "Date", "open": "Open", "high": "High", "low": "Low", "close": "Close", "volume": "Volume"})
        raw = run_technical_agent(df)
        res = _validate_agent_output("technical", raw)
        errors.pop("technical", None)
        trace = _append_trace(state, "technical_agent", "SUCCESS", f"label={res.get('label')} (attempt {attempt}/{MAX_RETRIES})")
        return {"technical": res, "errors": errors, "execution_trace": trace}
    except Exception as exc:
        retries["technical"] = attempt; errors["technical"] = str(exc)
        status = "unavailable" if attempt >= MAX_RETRIES else "failed"
        trace = _append_trace(state, "technical_agent", "ERROR", f"Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
        return {"technical": {"status": status, "label": "unavailable", "summary": f"Technical analysis unavailable: {exc}",
                              "metrics": {}, "insights": [], "limitations": ["Technical indicators could not be computed after bounded retries."]},
                "retry_counts": retries, "errors": errors, "execution_trace": trace}


def news_node(state: ResearchState) -> Dict[str, Any]:
    retries = dict(state["retry_counts"]); errors = dict(state["errors"])
    docs = list(state.get("source_documents") or [])
    attempt = retries.get("news", 0) + 1
    try:
        raw = run_news_agent(state["symbol"])
        res = _validate_agent_output("news", raw)
        errors.pop("news", None)
        retrieved_at = _utc_now_iso()
        articles = res.get("articles") or []
        for art in articles:
            if not isinstance(art, dict):
                continue
            title = art.get("title") or "Financial News Article"
            url = art.get("url") or f"https://finance.yahoo.com/quote/{state['symbol']}"
            pub_raw = art.get("date")
            digest = hashlib.sha256(f"{state['symbol']}|{title}|{url}".encode("utf-8")).hexdigest()
            if not any(d["content_hash"] == digest for d in docs):
                docs.append({"source_type": "news", "title": str(title)[:500], "source_url": str(url)[:1000],
                             "published_at": str(pub_raw) if pub_raw else None, "retrieved_at": retrieved_at, "content_hash": digest})
        trace = _append_trace(state, "news_agent", "SUCCESS", f"label={res.get('label')}, articles={len(articles)} (attempt {attempt}/{MAX_RETRIES})")
        return {"news": res, "errors": errors, "source_documents": docs, "execution_trace": trace}
    except Exception as exc:
        retries["news"] = attempt; errors["news"] = str(exc)
        status = "unavailable" if attempt >= MAX_RETRIES else "failed"
        trace = _append_trace(state, "news_agent", "ERROR", f"Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
        return {"news": {"status": status, "label": "unavailable", "summary": f"News analysis unavailable: {exc}",
                         "counts": {"articles": 0, "positive": 0, "negative": 0, "neutral": 0}, "articles": [], "insights": [],
                         "limitations": ["News feed unavailable after bounded retries; no headlines were fabricated."]},
                "retry_counts": retries, "errors": errors, "execution_trace": trace}


def risk_node(state: ResearchState) -> Dict[str, Any]:
    retries = dict(state["retry_counts"]); errors = dict(state["errors"])
    attempt = retries.get("risk", 0) + 1
    tech = state.get("technical") or {}
    news = state.get("news") or {}
    if tech.get("status") != "success" or "volatility annual pct" not in tech.get("metrics", {}):
        trace = _append_trace(state, "risk_agent", "SKIPPED", "Marked unavailable because upstream technical volatility metrics were unavailable.")
        return {"risk": {"status": "unavailable", "label": "unavailable",
                         "summary": "Risk analysis unavailable due to missing technical volatility inputs.", "metrics": {}, "conflicts": [],
                         "insights": [], "limitations": ["Risk metrics require valid historical volatility from the Technical Agent."]},
                "execution_trace": trace}
    try:
        raw = run_risk_agent(tech, news)
        res = _validate_agent_output("risk", raw)
        errors.pop("risk", None)
        trace = _append_trace(state, "risk_agent", "SUCCESS", f"label={res.get('label')} (attempt {attempt}/{MAX_RETRIES})")
        return {"risk": res, "errors": errors, "execution_trace": trace}
    except Exception as exc:
        retries["risk"] = attempt; errors["risk"] = str(exc)
        status = "unavailable" if attempt >= MAX_RETRIES else "failed"
        trace = _append_trace(state, "risk_agent", "ERROR", f"Attempt {attempt}/{MAX_RETRIES} failed: {exc}")
        return {"risk": {"status": status, "label": "unavailable", "summary": f"Risk analysis unavailable: {exc}", "metrics": {},
                         "conflicts": [], "insights": [], "limitations": ["Risk metrics unavailable after bounded retries."]},
                "retry_counts": retries, "errors": errors, "execution_trace": trace}


def supervisor_validate_node(state: ResearchState) -> Dict[str, Any]:
    retries = state.get("retry_counts", {})
    for agent_name in REQUIRED_AGENTS:
        agent_out = state.get(agent_name) or {}
        if agent_out.get("status") == "failed" and retries.get(agent_name, 0) < MAX_RETRIES:
            trace = _append_trace(state, "supervisor_validate", "RETRY_ROUTING",
                                  f"Routing back to {agent_name}_agent ({retries.get(agent_name, 0)}/{MAX_RETRIES}).")
            return {"execution_trace": trace}

    fund = state.get("fundamental") or {}; tech = state.get("technical") or {}
    news = state.get("news") or {}; risk = state.get("risk") or {}
    conflicts: List[str] = list(risk.get("conflicts") or [])
    fund_label = str(fund.get("label") or "").lower(); tech_label = str(tech.get("label") or "").lower()
    news_label = str(news.get("label") or "").lower(); risk_label = str(risk.get("label") or "").lower()

    if fund_label == "strong" and tech_label in {"downtrend", "bearish", "sideways"}:
        conflicts.append(f"Fundamental vs. Technical divergence: Fundamentals are rated '{fund_label}', "
                         f"while technical indicators show a '{tech_label}' regime.")
    if fund_label == "strong" and risk_label == "high":
        conflicts.append("Fundamental vs. Risk tension: Strong financial fundamentals coexist with high historical volatility/drawdown.")
    if tech_label in {"uptrend", "bullish"} and fund_label in {"weak", "poor"}:
        conflicts.append(f"Technical vs. Fundamental mismatch: Technical trend is '{tech_label}' despite '{fund_label}' fundamentals.")
    if news_label == "positive" and risk_label == "high":
        conflicts.append("Sentiment vs. Risk divergence: Positive news flow coexists with high historical downside risk.")
    for agent_name in REQUIRED_AGENTS:
        if (state.get(agent_name) or {}).get("status") == "unavailable":
            conflicts.append(f"Incomplete Workflow Coverage: {agent_name.capitalize()} Agent remained unavailable after {MAX_RETRIES} retries.")

    unique_conflicts = list(dict.fromkeys(conflicts))
    trace = _append_trace(state, "supervisor_validate", "PROCEED_TO_REPORT", f"Validation complete. Conflicts detected: {len(unique_conflicts)}.")
    update = {"conflicts": unique_conflicts, "execution_trace": trace}
    if risk.get("status") == "success":
        update["risk"] = {**risk, "conflicts": unique_conflicts,
                          "summary": f"Overall risk assessed as {risk_label}; {len(unique_conflicts)} conflicting finding(s)."}
    return update


def route_after_validation(state: ResearchState):
    retries = state.get("retry_counts", {})
    for agent_name in REQUIRED_AGENTS:
        agent_out = state.get(agent_name) or {}
        if agent_out.get("status") == "failed" and retries.get(agent_name, 0) < MAX_RETRIES:
            return f"{agent_name}_agent"
    return "report_agent"


def _agent_detail(out: Dict[str, Any], extra_keys=()) -> Dict[str, Any]:
    keys = ("status", "label", "summary", "metrics", "insights", "limitations") + tuple(extra_keys)
    return {k: out.get(k) for k in keys if k in out}


def report_generation_node(state: ResearchState) -> Dict[str, Any]:
    ticker = state["ticker"]; symbol = state["symbol"]; market = state["market"]
    generated_at = _utc_now_iso()
    fund = state.get("fundamental") or {}; tech = state.get("technical") or {}
    news = state.get("news") or {}; risk = state.get("risk") or {}
    conflicts = state.get("conflicts", []); clean_rows = state.get("clean_rows") or []
    latest_row = clean_rows[-1] if clean_rows else {}
    source_meta = state.get("source_meta") or {}

    market_citation = {
        "source_type": "market_data",
        "title": f"{symbol} OHLCV ({state['period']}) — {source_meta.get('name', 'Yahoo Finance')}",
        "source_url": source_meta.get("url", f"https://finance.yahoo.com/quote/{symbol}"),
        "published_at": latest_row.get("date"),
        "retrieved_at": source_meta.get("retrieved_at", generated_at),
        "content_hash": hashlib.sha256(json.dumps(clean_rows, sort_keys=True).encode()).hexdigest(),
    }
    all_citations = [market_citation] + list(state.get("source_documents") or [])

    fund_score = _extract_score(fund); tech_score = _extract_score(tech)
    news_label = str(news.get("label") or "neutral").lower()
    risk_label = str(risk.get("label") or "moderate").lower()
    news_score = 1 if news_label == "positive" else (-1 if news_label == "negative" else 0)
    risk_adj = -1.0 if risk_label == "high" else (0.5 if risk_label == "low" else 0.0)
    composite_score = round(float(fund_score) + float(tech_score) + news_score + risk_adj, 2)

    stance = ("BUY" if composite_score >= 3.0 else "HOLD / ACCUMULATE" if composite_score >= 0.5
              else "HOLD" if composite_score >= -1.5 else "SELL / AVOID")

    ai_summary = ""
    api_key = os.getenv("GEMINI_API_KEY")
    if genai and api_key:
        try:
            client = genai.Client(api_key=api_key)
            prompt = (f"You are an equity research analyst. Write a concise 4-sentence objective synthesis for {ticker} ({market}) "
                      f"strictly grounded in these verified agent outputs without inventing any facts or numbers:\n"
                      f"Fundamental: {json.dumps(fund, default=str)}\nTechnical: {json.dumps(tech, default=str)}\n"
                      f"News: {json.dumps(news, default=str)}\nRisk: {json.dumps(risk, default=str)}\nConflicts: {json.dumps(conflicts)}")
            resp = client.models.generate_content(model="gemini-3.5-flash-lite", contents=prompt)
            ai_summary = (resp.text or "").strip()
        except Exception as exc:
            print(f"Gemini summary failed: {exc}")
            ai_summary = ""
    if not ai_summary:
        ai_summary = (f"Multi-agent synthesis for {ticker} ({market}) indicates an overall stance of {stance} "
                      f"(composite score: {composite_score}). Fundamentals are rated '{fund.get('label', 'N/A')}', "
                      f"technical indicators reflect a '{tech.get('label', 'N/A')}' trend, news sentiment is '{news_label}', "
                      f"and overall risk is assessed as '{risk_label}'.")

    unique_limitations = list(dict.fromkeys(
        list(fund.get("limitations") or []) + list(tech.get("limitations") or [])
        + list(news.get("limitations") or []) + list(risk.get("limitations") or [])
        + ["AI-generated interpretations synthesize historical and retrieved inputs and do not constitute investment advice."]))

    trace = _append_trace(state, "report_agent", "REPORT_GENERATED",
                          f"Consolidated research report compiled with stance={stance}, sources={len(all_citations)}.")
    final_report = {
        "ticker": ticker, "symbol": symbol, "market": market, "generated_at": generated_at,
        "stance": stance, "composite_score": composite_score,
        "company_overview": {"ticker": ticker, "symbol": symbol, "market": market,
                             "analysis_period": state["period"], **(fund.get("profile") or {})},
        "agent_details": {
            "fundamental": _agent_detail(fund, ("metric_sources", "reconciliation")),
            "technical": _agent_detail(tech),
            "news": _agent_detail(news, ("counts", "articles")),
            "risk": _agent_detail(risk, ("conflicts",)),
        },
        "factual_data": {"ticker": ticker, "market": market, "analysis_period": state["period"], "retrieved_at": generated_at,
                         "ohlcv_rows_validated": len(clean_rows), "latest_close": latest_row.get("close"),
                         "latest_volume": latest_row.get("volume"), "news_articles_count": len(news.get("articles") or []),
                         "sources": all_citations},
        "calculated_metrics": {"composite_score": composite_score, "fundamental_score": fund_score, "technical_score": tech_score,
                               "fundamental_metrics": fund.get("metrics", {}), "technical_indicators": tech.get("metrics", {}),
                               "risk_metrics": risk.get("metrics", {})},
        "ai_interpretation": {"executive_summary": ai_summary, "bull_case": (fund.get("insights") or [])[:3],
                              "bear_case": (risk.get("insights") or [])[:3], "conflicting_findings": conflicts,
                              "agent_breakdown": {"fundamental": fund.get("label", "unavailable"), "technical": tech.get("label", "unavailable"),
                                                  "news": news_label, "risk": risk_label},
                              "agent_statuses": {a: (state.get(a) or {}).get("status", "unknown") for a in REQUIRED_AGENTS}},
        "limitations": unique_limitations, "execution_trace": trace,
    }
    return {"execution_trace": trace, "final_report": final_report}


def build_research_graph():
    graph = StateGraph(ResearchState)
    graph.add_node("supervisor_plan", supervisor_plan_node)
    graph.add_node("fundamental_agent", fundamental_node)
    graph.add_node("technical_agent", technical_node)
    graph.add_node("news_agent", news_node)
    graph.add_node("risk_agent", risk_node)
    graph.add_node("supervisor_validate", supervisor_validate_node)
    graph.add_node("report_agent", report_generation_node)
    graph.set_entry_point("supervisor_plan")
    graph.add_edge("supervisor_plan", "fundamental_agent")
    graph.add_edge("fundamental_agent", "technical_agent")
    graph.add_edge("technical_agent", "news_agent")
    graph.add_edge("news_agent", "risk_agent")
    graph.add_edge("risk_agent", "supervisor_validate")
    graph.add_conditional_edges("supervisor_validate", route_after_validation,
                                {"fundamental_agent": "fundamental_agent", "technical_agent": "technical_agent",
                                 "news_agent": "news_agent", "risk_agent": "risk_agent", "report_agent": "report_agent"})
    graph.add_edge("report_agent", END)
    return graph.compile()


research_graph = build_research_graph()