import json
from typing import TypedDict
from google import genai
from langgraph.graph import END, StateGraph
from app.config import settings

class AgentState(TypedDict):
    bundle: dict
    technical_out: dict
    fundamental_out: dict
    news_out: dict
    risk_out: dict
    conflicts: list
    retries: int
    report_markdown: str
    summary: str
    limitations: str

def technical_node(state: AgentState) -> dict:
    t = state["bundle"].get("technical", {})
    close, sma20, rsi = t.get("latest_close"), t.get("sma_20"), t.get("rsi_14")
    signal = "neutral"
    if close is not None and sma20 is not None:
        signal = "bullish" if close > sma20 else "bearish"
    if rsi is not None and rsi >= 70:
        signal += " (overbought)"
    elif rsi is not None and rsi <= 30:
        signal += " (oversold)"
    return {"technical_out": {"status": "completed", "signal": signal, "metrics": t}}

def fundamental_node(state: AgentState) -> dict:
    f = state["bundle"].get("fundamental", {})
    margin, pe, de = f.get("profit_margin_pct"), f.get("pe_ratio"), f.get("debt_to_equity")
    notes = []
    if margin is not None:
        notes.append("healthy margin" if margin >= 10 else "thin/negative margin")
    if pe is not None and pe > 40:
        notes.append("elevated P/E")
    if de is not None and de > 200:
        notes.append("high leverage")
    return {"fundamental_out": {"status": "completed", "notes": notes or ["partial data"], "metrics": f}}

def news_node(state: AgentState) -> dict:
    items = state["bundle"].get("news", [])
    pos = ("beat", "surge", "record", "profit", "growth", "upgrade", "launch", "win")
    neg = ("drop", "fall", "miss", "lawsuit", "probe", "cut", "loss", "downgrade", "risk")
    scored, counts = [], {"positive": 0, "negative": 0, "neutral": 0}
    for n in items:
        txt = (n.get("title") or "").lower()
        label = "positive" if any(w in txt for w in pos) else ("negative" if any(w in txt for w in neg) else "neutral")
        counts[label] += 1
        scored.append({**n, "sentiment": label})
    return {"news_out": {"status": "completed" if scored else "partial", "counts": counts, "articles": scored}}

def risk_node(state: AgentState) -> dict:
    r = state["bundle"].get("risk", {})
    vol = r.get("annualized_volatility_pct") or 0.0
    tier = "High" if vol >= 40 else ("Moderate" if vol >= 20 else "Low")
    return {"risk_out": {"status": "completed", "tier": tier, "metrics": r}}

def supervisor_node(state: AgentState) -> dict:
    conflicts = []
    tech_sig = state["technical_out"].get("signal", "")
    fund_notes = " ".join(state["fundamental_out"].get("notes", []))
    news_counts = state["news_out"].get("counts", {})
    if "bullish" in tech_sig and ("high leverage" in fund_notes or "thin/negative margin" in fund_notes):
        conflicts.append("Technical trend is bullish while fundamentals show margin or leverage pressure.")
    if "bearish" in tech_sig and news_counts.get("positive", 0) > news_counts.get("negative", 0) + 1:
        conflicts.append("Price trend is bearish despite predominantly positive recent headlines.")
    return {"conflicts": conflicts}

def report_node(state: AgentState) -> dict:
    b = state["bundle"]
    limitations = (
        "Research analysis only; NOT guaranteed investment advice. "
        "Figures come from Yahoo Finance/yfinance at retrieval time; missing filings or API limits may apply."
    )
    fallback_summary = f"{b.get('company_name')} ({b.get('symbol')}): Tech={state['technical_out'].get('signal')}, Risk={state['risk_out'].get('tier')}."
    payload = json.dumps({"symbol": b.get("symbol"), "company": b.get("company_name"), "technical": state["technical_out"], "fundamental": state["fundamental_out"], "news": state["news_out"], "risk": state["risk_out"], "conflicts": state["conflicts"], "retrieved_at": b.get("retrieved_at")}, default=str)
    report_md = ""
    if settings.gemini_api_key:
        try:
            client = genai.Client(api_key=settings.gemini_api_key)
            prompt = (
                "You are a factual stock research synthesizer. Use ONLY the JSON data below. "
                "Never invent prices, ratios, or news. Write Markdown sections: Overview, Technical, Fundamental, "
                "News Sentiment, Risk & Conflicts, Limitations & Disclaimer.\n" + payload
            )
            resp = client.models.generate_content(model=settings.gemini_model, contents=prompt)
            report_md = (resp.text or "").strip()
        except Exception as exc:
            report_md = f"Gemini synthesis fallback ({exc}):\n\n" + fallback_summary
    if not report_md:
        report_md = f"# {b.get('company_name')} ({b.get('symbol')}) Research Report\n\n" + fallback_summary + "\n\nConflicts: " + (", ".join(state["conflicts"]) or "None detected")
    return {"report_markdown": report_md, "summary": fallback_summary, "limitations": limitations}

def build_graph():
    g = StateGraph(AgentState)
    g.add_node("technical", technical_node)
    g.add_node("fundamental", fundamental_node)
    g.add_node("news", news_node)
    g.add_node("risk", risk_node)
    g.add_node("supervisor", supervisor_node)
    g.add_node("report", report_node)
    g.set_entry_point("technical")
    g.add_edge("technical", "fundamental")
    g.add_edge("fundamental", "news")
    g.add_edge("news", "risk")
    g.add_edge("risk", "supervisor")
    g.add_edge("supervisor", "report")
    g.add_edge("report", END)
    return g.compile()

RESEARCH_GRAPH = build_graph()
