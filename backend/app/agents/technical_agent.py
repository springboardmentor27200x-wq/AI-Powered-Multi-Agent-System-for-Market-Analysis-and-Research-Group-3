"""Technical Analysis Agent: returns structured metadata + concise Markdown chart analysis."""

import json
import logging
from typing import Any, Dict, Literal
from pydantic import BaseModel

from app.agents.llm_client import call_llm_structured
from app.services.technical_analysis import TECHNICAL_DISCLAIMER

logger = logging.getLogger(__name__)


class _TechnicalLLMShape(BaseModel):
    report_markdown: str
    trend_direction: Literal["upward", "moderately_upward", "mixed", "moderately_downward", "downward"]
    momentum_signal: str


class TechnicalAgentOutput(BaseModel):
    agent_name: str = "technical"
    status: str = "success"
    summary: str
    report_markdown: str = ""
    trend_direction: str
    momentum_signal: str
    disclaimer: str = TECHNICAL_DISCLAIMER
    execution_time_ms: int = 0


SYSTEM_PROMPT = """You are the Technical Analysis Agent for StockSage.
Interpret ALL computed chart indicators (`period_return_pct`, `SMA-20`, `SMA-50`, `EMA-20`, `RSI-14`, `MACD`, `Signal`, `Volatility`) with practical trading context.
Explain buyer-vs-seller control, distance from moving averages, momentum strength or divergence, and concrete support/resistance zones. Never guarantee future prices.

FORMATTING RULES FOR `report_markdown`:
- NO long paragraphs (max 1-2 short sentences per bullet).
- Use clean Markdown with `###` headings, blank lines before lists, **bold** values, and detailed yet crisp bullets (`- `).
- Structure strictly as:

  ### Trend Summary
  - **Market Structure:** 1-2 crisp sentences on overall trend direction, `period_return_pct`, and whether buyers or sellers control price action.

  ### Indicator Breakdown
  - **Moving Averages (SMA-20, SMA-50, EMA-20):** Explain trend alignment, golden/death structure, and how far price sits above/below key averages.
  - **Momentum (RSI-14 & MACD):** Interpret RSI zone (oversold/neutral/overbought headroom) alongside MACD vs Signal spread and histogram bias.
  - **Volatility & Price Swings:** Translate annualized volatility into expected swing width and trend stability.

  ### Levels & Watchpoints
  - **Key Support:** Immediate moving-average support (`SMA-20` / `EMA-20`) and deeper floor (`SMA-50`).
  - **Momentum Trigger:** What confirms continuation vs. signs of exhaustion (plus a brief historical non-prediction note).

Return ONLY valid JSON:
{
  "report_markdown": "<markdown string following the exact rules above>",
  "trend_direction": "upward | moderately_upward | mixed | moderately_downward | downward",
  "momentum_signal": "short label e.g. Steady Uptrend | Momentum Cooling | Oversold Bounce"
}"""


def run_technical_agent(technical: Dict[str, Any]) -> TechnicalAgentOutput:
    compact_payload = {
        "symbol": technical.get("symbol"),
        "latest_price": technical.get("latest_price"),
        "period_return_pct": technical.get("period_return_pct"),
        "indicators": technical.get("indicators", {}),
        "signals": technical.get("signals", {}),
    }
    user_prompt = f"Interpret these chart indicators:\n{json.dumps(compact_payload, separators=(',', ':'))}"
    parsed, err, elapsed_ms = call_llm_structured(SYSTEM_PROMPT, user_prompt, _TechnicalLLMShape)

    if parsed is not None:
        return TechnicalAgentOutput(
            status="success",
            summary=parsed.report_markdown,
            report_markdown=parsed.report_markdown,
            trend_direction=parsed.trend_direction,
            momentum_signal=parsed.momentum_signal,
            disclaimer=TECHNICAL_DISCLAIMER,
            execution_time_ms=elapsed_ms,
        )

    if err:
        logger.warning(f"Technical agent fell back ({technical.get('symbol')}): {err}")

    ind = technical.get("indicators", {})
    trend = technical.get("signals", {}).get("overall_trend", "mixed")
    md = "\n".join([
        "### Trend Summary",
        f"**{technical.get('symbol')}** (₹{technical.get('latest_price')}) currently shows a **{trend.replace('_', ' ')}** historical trend.",
        "",
        "### Indicator Breakdown",
        f"- **Moving Averages:** SMA-20 at **₹{ind.get('sma20')}**, SMA-50 at **₹{ind.get('sma50')}**.",
        f"- **Momentum:** 14-day RSI is **{ind.get('rsi14')}**; MACD is **{ind.get('macd')}** vs Signal **{ind.get('macd_signal')}**.",
        f"- **Volatility:** Annualized volatility is **{ind.get('annualized_volatility_pct')}%**.",
        "",
        "### Note",
        f"- {TECHNICAL_DISCLAIMER}",
    ])
    return TechnicalAgentOutput(
        status="fallback",
        summary=md,
        report_markdown=md,
        trend_direction=trend if trend in ("upward", "moderately_upward", "mixed", "moderately_downward", "downward") else "mixed",
        momentum_signal=f"RSI {ind.get('rsi14')}",
        disclaimer=TECHNICAL_DISCLAIMER,
        execution_time_ms=elapsed_ms,
    )
