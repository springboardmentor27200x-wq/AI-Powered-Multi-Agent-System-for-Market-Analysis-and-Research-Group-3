"""Multi-agent API router: runs LangGraph supervisor research workflow and agent chat."""

import json
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from app.agents.fundamental_agent import FundamentalAgentOutput, run_fundamental_agent
from app.agents.llm_client import call_llm_chat
from app.agents.news_agent import NewsAgentOutput, run_news_agent
from app.agents.report_agent import ConsolidatedReportOutput
from app.agents.risk_agent import RiskAgentOutput, run_risk_agent
from app.agents.supervisor import execute_research_workflow
from app.agents.technical_agent import TechnicalAgentOutput, run_technical_agent
from app.core.config import settings
from app.db.persistence import save_research_run
from app.models.schemas import (
    FundamentalAnalysisResponse,
    NewsItem,
    RiskAnalysisResponse,
    TechnicalAnalysisResponse,
    TickerResult,
)
from app.routers.analysis import _fetch_warmup_history
from app.routers.auth import optional_jwt
from app.routers.search import resolve_yfinance_symbol
from app.services.fundamental_analysis import fetch_and_compute_fundamentals
from app.services.news_service import fetch_stock_news
from app.services.risk_analysis import assess_risk_metrics
from app.services.technical_analysis import analyze_technical_indicators

router = APIRouter(prefix="/api/agents", tags=["agents"])


class AgentOutputsBundle(BaseModel):
    model: str
    fundamental: FundamentalAgentOutput
    technical: TechnicalAgentOutput
    news: NewsAgentOutput
    risk: RiskAgentOutput


class FullAgentResearchResponse(BaseModel):
    task_id: Optional[str] = None
    persisted: bool = False
    resolved: TickerResult
    period: str
    technical: TechnicalAnalysisResponse
    fundamentals: FundamentalAnalysisResponse
    risk: RiskAnalysisResponse
    news: List[NewsItem]
    agents: AgentOutputsBundle
    report: ConsolidatedReportOutput
    source_documents: List[Dict[str, Any]] = Field(default_factory=list)
    execution_log: List[Dict[str, Any]] = Field(default_factory=list)


class AgentChatRequest(BaseModel):
    symbol: str
    question: str = Field(..., min_length=1, max_length=1000)
    agent_focus: Literal["report", "fundamental", "technical", "news", "risk"] = "report"
    context: Optional[Dict[str, Any]] = None
    history: List[Dict[str, str]] = Field(default_factory=list)


class AgentChatResponse(BaseModel):
    agent: str
    model: str
    reply: str
    latency_ms: int


@router.get("/analyze", response_model=FullAgentResearchResponse)
def run_all_individual_agents(
    symbol: str = Query(..., description="NSE ticker or company name, e.g. INFY"),
    period: str = Query("3mo", pattern="^(1mo|3mo|6mo|1y)$"),
    user: Optional[dict] = Depends(optional_jwt),
):
    """
    Executes the LangGraph Supervisor workflow: collects market data & sources,
    runs Fundamental, Technical, News, and Risk agents with bounded retries,
    synthesizes a consolidated report, and persists to Supabase when signed in.
    """
    try:
        state = execute_research_workflow(symbol_query=symbol, period=period)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    agent_outputs = state.get("agent_outputs") or {}
    task_id: Optional[str] = None
    persisted = False
    if user and user.get("sub"):
        task_id = save_research_run(
            user_id=user["sub"],
            raw_token=user.get("_raw_token"),
            symbol=symbol,
            period=period,
            state=state,
        )
        persisted = bool(task_id)

    return FullAgentResearchResponse(
        task_id=task_id,
        persisted=persisted,
        resolved=TickerResult(**state["resolved"]),
        period=period,
        technical=TechnicalAnalysisResponse(**state["technical"]),
        fundamentals=FundamentalAnalysisResponse(**state["fundamentals"]),
        risk=RiskAnalysisResponse(**state["risk"]),
        news=[NewsItem(**item) for item in state["news"]],
        agents=AgentOutputsBundle(
            model=settings.gemini_model,
            fundamental=FundamentalAgentOutput(**agent_outputs["fundamental"]),
            technical=TechnicalAgentOutput(**agent_outputs["technical"]),
            news=NewsAgentOutput(**agent_outputs["news"]),
            risk=RiskAgentOutput(**agent_outputs["risk"]),
        ),
        report=ConsolidatedReportOutput(**state["report"]),
        source_documents=state.get("source_documents") or [],
        execution_log=state.get("execution_log") or [],
    )


@router.get("/single/{agent_name}")
def run_single_agent(
    agent_name: Literal["fundamental", "technical", "news", "risk"],
    symbol: str = Query(..., description="NSE ticker or company name, e.g. INFY"),
    period: str = Query("3mo", pattern="^(1mo|3mo|6mo|1y)$"),
):
    """Run any individual specialist agent independently and inspect its structured JSON output."""
    resolved = resolve_yfinance_symbol(symbol)
    yf_symbol = resolved["yfinance_symbol"]

    if agent_name == "fundamental":
        return run_fundamental_agent(fetch_and_compute_fundamentals(yf_symbol))
    if agent_name == "technical":
        df, bars = _fetch_warmup_history(yf_symbol, period)
        return run_technical_agent(analyze_technical_indicators(df, symbol=yf_symbol, display_bars=bars))
    if agent_name == "news":
        news_data = fetch_stock_news(symbol=yf_symbol, company_name=resolved["company_name"])
        return run_news_agent(yf_symbol, news_data)
    if agent_name == "risk":
        df, bars = _fetch_warmup_history(yf_symbol, period)
        window_df = df.iloc[-bars:] if len(df) > bars else df
        risk_data = assess_risk_metrics(window_df, symbol=yf_symbol)
        return run_risk_agent(risk_data, {}, {}, {})

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown agent")


@router.post("/chat", response_model=AgentChatResponse)
def agent_chat_followup(req: AgentChatRequest):
    """Conversational follow-up grounded in the current stock's computed metrics and agent findings."""
    agent_scope = {
        "report": ("Supervisor & Report Synthesis Agent", "Synthesize across Fundamental, Technical, News, and Risk findings, explain conflicts, and answer overall research questions."),
        "fundamental": ("Fundamental Analysis Agent", "ONLY discuss valuation, profitability, balance sheet, growth, and financial statements."),
        "technical": ("Technical Analysis Agent", "ONLY discuss price action, moving averages, RSI, MACD, volatility, and chart levels."),
        "news": ("News & Sentiment Agent", "ONLY discuss recent news headlines, corporate events, announcements, and news sentiment. Do NOT cite SMA/RSI/MACD or P/E/ROE."),
        "risk": ("Risk Analysis Agent", "Discuss quantitative risk (volatility, drawdown, VaR), conflicting signals, and downside/upside scenarios."),
    }
    agent_label, scope_rule = agent_scope[req.agent_focus]

    compact_ctx = req.context or {}
    system_prompt = (
        f"You are the {agent_label} on StockSage, an agentic stock research & advisory platform.\n"
        f"DOMAIN RULE: {scope_rule}\n"
        f"ADVISORY RULE: When asked whether to invest/buy/hold/sell, NEVER refuse or start with 'I am an AI / I cannot provide buy/sell recommendations'. "
        f"Instead, give a direct, data-backed research advisory stance from YOUR domain (e.g., Supportive / Cautious / Mixed / Wait-and-Watch), cite the specific evidence in your context, and end with a short 1-line informational-use note.\n"
        f"FORMAT: Concise Markdown with short bullets (`- `) and **bold** key points. No long paragraphs.\n\n"
        f"VERIFIED DOMAIN CONTEXT FOR {req.symbol}:\n{json.dumps(compact_ctx, separators=(',', ':'))[:3500]}"
    )

    recent_history = [
        {"role": m["role"], "content": m["content"]}
        for m in req.history[-6:]
        if m.get("role") in ("user", "assistant") and m.get("content")
    ]
    recent_history.append({"role": "user", "content": req.question})

    reply, _, latency_ms = call_llm_chat(system_prompt, recent_history)
    return AgentChatResponse(
        agent=req.agent_focus,
        model=settings.gemini_model,
        reply=reply,
        latency_ms=latency_ms,
    )
