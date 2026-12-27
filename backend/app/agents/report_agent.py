"""Report Generation Agent: consolidates all 4 specialized agents into a single audit-backed report."""

import json
import logging
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.agents.llm_client import call_llm_structured

logger = logging.getLogger(__name__)


class _ConsolidatedReportLLMShape(BaseModel):
    executive_summary: str
    recommendation: Literal["BUY", "HOLD", "SELL", "NEUTRAL"]
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    conflicting_findings: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    report_markdown: str


class ConsolidatedReportOutput(BaseModel):
    agent_name: str = "supervisor"
    status: str = "success"
    executive_summary: str
    recommendation: str
    confidence_score: float
    conflicting_findings: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    report_markdown: str
    execution_time_ms: int = 0


SYSTEM_PROMPT = """You are the Lead Equity Research Advisor & Report Generation Agent for StockSage (an AI research advisory platform for NSE stocks, NOT a broker).
Your job is NOT to mechanically copy-paste bullet lists from the other 4 agents. Instead, read ALL 4 agent insights alongside the verified quantitative data and write an insightful, advisor-grade consolidated research report.

RULES:
1. Synthesize & advise across domains: Explain HOW fundamentals, technicals, news catalysts, and risk interact to justify your stance (`BUY` / `HOLD` / `SELL` / `NEUTRAL`) and confidence score. Weave key numbers naturally into analytical points instead of dumping raw metric-by-metric bullet lists.
2. Explicitly separate **Factual Data & Computed Metrics** from **AI-Generated Interpretation** (as required by StockSage audit standards).
3. Highlight **conflicting findings** across agents openly and give actionable **watchpoints** (price levels, earnings/deal execution, volatility risk).
4. Include clickable **Supporting Source Links & Timestamps** (`[Title](url)` with date/publisher) using ONLY URLs present in `supporting_sources` — never invent URLs.
5. State exact **Data Limitations** based strictly on `period`, `missing_fundamental_fields`, and `failed_or_unavailable_agents` (never invent window lengths like '30-day' if `period` is `3mo`).
6. STRICT FORMATTING (NO LONG PARAGRAPHS): Write ONLY clean Markdown using `###` headings and short bullet points (`- **Label:** 1 concise line`). Max 1–2 short sentences (~25 words) per bullet. Never output multi-sentence narrative paragraphs. Leave a blank line between each heading and its bullet list.
7. NEVER refuse advisory questions or open with 'I am an AI / does not constitute financial advice' boilerplate.

Structure `report_markdown` using this exact bulleted Markdown format:

### Advisory Verdict & Thesis
- **Stance:** **BUY | HOLD | SELL | NEUTRAL** (**Confidence:** XX%)
- **Core Thesis:** Explain clearly WHY valuation, trend, news catalysts, and risk align to justify this stance.
- **Agent Consensus & Resolution:** Weigh how Fundamental, Technical, News, and Risk views agree or diverge, and why the final stance resolves any caution.
- **Investor Fit & Horizon:** Who this setup suits (long-term compounder, momentum swing, or wait-and-watch) given current volatility.

### Factual Baseline vs. AI Interpretation
- **Verified Market & Financial Facts:** Key observed price, `period`, P/E, P/B, ROE, margins, growth, and debt figures.
- **Computed Technical & Risk Signals:** `SMA-20/50`, `EMA-20`, `RSI-14`, `MACD`, `Max Drawdown`, `95% VaR`, and `Sharpe proxy` readings.
- **AI Synthesis:** Forward-looking interpretation connecting earnings durability, valuation cushion, and momentum sustainability.

### Cross-Agent Conflicts & Watchpoints
- **Signal Tension:** Specific disagreement across Fundamental, Technical, News, and Risk views (1-2 bullets).
- **Upside Confirmation:** Price or earnings/deal triggers that strengthen conviction.
- **Downside Invalidation:** Specific moving-average breaks (`SMA-20`, `SMA-50`) or fundamental misses that weaken the thesis.

### Key Catalysts & Supporting Sources
- **Catalyst & Source:** Explain why the news/catalyst matters + concise clickable link `[Short Headline](source_url)` (Publisher, Date) (2-4 bullets max).

### Data Limitations
- **Scope & Gaps:** Exact `period` window, missing fields, or unavailable feeds + 1-line informational advisory note.

Return ONLY valid JSON matching:
{
  "executive_summary": "2-3 crisp advisor thesis sentences",
  "recommendation": "BUY | HOLD | SELL | NEUTRAL",
  "confidence_score": 0.72,
  "conflicting_findings": ["conflict 1, or empty array"],
  "limitations": ["limitation 1"],
  "report_markdown": "<markdown string following the exact headings above>"
}"""


def run_report_generation_agent(
    symbol: str,
    company_name: str,
    period: str,
    fundamentals: Dict[str, Any],
    technical: Dict[str, Any],
    risk: Dict[str, Any],
    agent_outputs: Dict[str, Dict[str, Any]],
    failed_agents: List[str],
    source_count: int,
    source_documents: Optional[List[Dict[str, Any]]] = None,
) -> ConsolidatedReportOutput:
    """Synthesizes all 4 agent outputs, raw deterministic metrics, and source links into an advisor report."""
    supporting_sources = [
        {
            "agent": s.get("agent_name"),
            "title": s.get("title"),
            "url": s.get("source_url"),
            "timestamp": s.get("published_at") or s.get("retrieved_at"),
        }
        for s in (source_documents or [])[:10]
        if s.get("source_url")
    ]
    compact_payload = {
        "symbol": symbol,
        "company_name": company_name,
        "period": period,
        "source_documents_count": source_count,
        "supporting_sources": supporting_sources,
        "failed_or_unavailable_agents": failed_agents,
        "factual_metrics": {
            "latest_price": technical.get("latest_price"),
            "period_return_pct": technical.get("period_return_pct"),
            "technical_indicators": technical.get("indicators"),
            "valuation": fundamentals.get("valuation"),
            "profitability": fundamentals.get("profitability"),
            "financial_stability": fundamentals.get("financial_stability"),
            "growth": fundamentals.get("growth"),
            "risk_level": risk.get("risk_level"),
            "risk_metrics": risk.get("metrics"),
            "missing_fundamental_fields": fundamentals.get("data_quality", {}).get("missing_fields", []),
        },
        "agent_findings": {
            "fundamental": {
                "status": agent_outputs.get("fundamental", {}).get("status"),
                "valuation": agent_outputs.get("fundamental", {}).get("valuation_assessment"),
                "health": agent_outputs.get("fundamental", {}).get("financial_health"),
                "summary": agent_outputs.get("fundamental", {}).get("report_markdown"),
            },
            "technical": {
                "status": agent_outputs.get("technical", {}).get("status"),
                "trend": agent_outputs.get("technical", {}).get("trend_direction"),
                "momentum": agent_outputs.get("technical", {}).get("momentum_signal"),
                "summary": agent_outputs.get("technical", {}).get("report_markdown"),
            },
            "news": {
                "status": agent_outputs.get("news", {}).get("status"),
                "sentiment": agent_outputs.get("news", {}).get("overall_sentiment"),
                "conflicting_reports": agent_outputs.get("news", {}).get("conflicting_reports", []),
                "summary": agent_outputs.get("news", {}).get("report_markdown"),
            },
            "risk": {
                "status": agent_outputs.get("risk", {}).get("status"),
                "risk_level": agent_outputs.get("risk", {}).get("risk_level"),
                "conflicting_findings": agent_outputs.get("risk", {}).get("conflicting_findings", []),
                "limitations": agent_outputs.get("risk", {}).get("limitations", []),
                "summary": agent_outputs.get("risk", {}).get("report_markdown"),
            },
        },
    }

    user_prompt = f"Synthesize an advisor-grade consolidated report for {symbol} ({period}):\n{json.dumps(compact_payload, separators=(',', ':'))}"
    parsed, err, elapsed_ms = call_llm_structured(
        SYSTEM_PROMPT,
        user_prompt,
        _ConsolidatedReportLLMShape,
        temperature=0.3,
        max_tokens=3600,
    )

    if parsed is not None:
        return ConsolidatedReportOutput(
            status="success",
            executive_summary=parsed.executive_summary,
            recommendation=parsed.recommendation,
            confidence_score=round(float(parsed.confidence_score), 2),
            conflicting_findings=parsed.conflicting_findings,
            limitations=parsed.limitations,
            report_markdown=parsed.report_markdown,
            execution_time_ms=elapsed_ms,
        )

    if err:
        logger.warning(f"Report generation agent fell back ({symbol}): {err}")

    # Deterministic fallback report synthesis if LLM is unreachable
    val = fundamentals.get("valuation", {})
    prof = fundamentals.get("profitability", {})
    ind = technical.get("indicators", {})
    risk_m = risk.get("metrics", {})
    trend = technical.get("signals", {}).get("overall_trend", "mixed")
    news_sent = agent_outputs.get("news", {}).get("overall_sentiment", "neutral")
    risk_level = risk.get("risk_level", "MODERATE")

    conflicts = list(agent_outputs.get("risk", {}).get("conflicting_findings", []))
    if "upward" in trend and news_sent == "negative":
        conflicts.append("Upward price trend contrasts with negative recent news sentiment.")
    if "downward" in trend and (prof.get("roe_pct") or 0) >= 15:
        conflicts.append("Downward price trend despite healthy ROE profitability.")

    missing = fundamentals.get("data_quality", {}).get("missing_fields", [])
    limitations = list(risk.get("limitations", []))
    if missing:
        limitations.append(f"Missing fundamental fields: {', '.join(missing)}.")
    if failed_agents:
        limitations.append(f"Agents running in deterministic fallback mode: {', '.join(failed_agents)}.")

    # Heuristic stance
    if "upward" in trend and risk_level != "HIGH" and (prof.get("roe_pct") or 0) >= 15:
        rec = "HOLD" if (val.get("pe_ratio") or 0) > 35 else "BUY"
        conf = 0.65
    elif risk_level == "HIGH" and "downward" in trend:
        rec = "SELL"
        conf = 0.60
    else:
        rec = "HOLD"
        conf = 0.55

    exec_sum = (
        f"{company_name} ({symbol}) trades at ₹{technical.get('latest_price')} with a {trend.replace('_', ' ')} "
        f"price trend, {risk_level.lower()} quantitative risk, and {news_sent} news sentiment."
    )
    source_lines = [
        f"- [{s.get('title') or s.get('source_type')}]({s['source_url']}) ({(s.get('published_at') or s.get('retrieved_at') or '')[:10]})"
        for s in (source_documents or [])[:6]
        if s.get("source_url")
    ]
    md = "\n".join([
        "### Advisory Verdict & Thesis",
        f"- **Stance:** **{rec}** (**Confidence:** {int(conf * 100)}%)",
        f"- **Core Thesis:** {exec_sum}",
        "",
        "### Factual Baseline vs. AI Interpretation",
        f"- **Verified Facts:** ₹{technical.get('latest_price')} (`{period}`, {technical.get('period_return_pct', 'N/A')}% return); P/E **{val.get('pe_ratio', 'N/A')}**, P/B **{val.get('pb_ratio', 'N/A')}**, ROE **{prof.get('roe_pct', 'N/A')}%**, Net Margin **{prof.get('net_margin_pct', 'N/A')}%**.",
        f"- **Computed Signals:** {trend.replace('_', ' ').title()} trend (SMA-20 ₹{ind.get('sma20', 'N/A')}, SMA-50 ₹{ind.get('sma50', 'N/A')}, RSI-14 **{ind.get('rsi14', 'N/A')}**, MACD **{ind.get('macd', 'N/A')}**); **{risk_level}** risk (Max DD **{risk_m.get('max_drawdown_pct', 'N/A')}%**, Vol **{risk_m.get('annualized_volatility_pct', 'N/A')}%**).",
        f"- **AI Synthesis:** {'Quality/valuation cushion supports upside if moving-average support holds.' if rec == 'BUY' else 'Balanced risk-reward favors waiting for clearer trend confirmation.' if rec == 'HOLD' else 'Elevated drawdown and weak trend warrant caution until earnings stabilize.'}",
        "",
        "### Cross-Agent Conflicts & Watchpoints",
        *([f"- **Conflict:** {c}" for c in conflicts] or ["- **Conflict:** No major cross-signal conflicts flagged across agents."]),
        f"- **Watchpoints:** Track SMA-20 (`₹{ind.get('sma20', 'N/A')}`), SMA-50 (`₹{ind.get('sma50', 'N/A')}`), and upcoming margin/revenue updates.",
        "",
        "### Key Catalysts & Supporting Sources",
        *(source_lines or ["- No clickable external source links recorded for this window."]),
        "",
        "### Data Limitations",
        *([f"- {lim}" for lim in limitations] or [f"- Covers `{period}` historical OHLCV and public financial feeds."]),
        "- Informational research advisory only; not a registered brokerage recommendation.",
    ])

    return ConsolidatedReportOutput(
        status="fallback",
        executive_summary=exec_sum,
        recommendation=rec,
        confidence_score=conf,
        conflicting_findings=conflicts,
        limitations=limitations,
        report_markdown=md,
        execution_time_ms=elapsed_ms,
    )
