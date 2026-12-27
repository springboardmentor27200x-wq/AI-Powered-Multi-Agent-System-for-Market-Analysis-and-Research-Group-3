"""LangGraph Supervisor Agent: orchestrates data collection, parallel agents, bounded retries, and report synthesis."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import time
from typing import Any, Dict, List, Optional, TypedDict
from unittest.mock import MagicMock
import yfinance as yf
from langgraph.graph import END, START, StateGraph

from app.agents.fundamental_agent import run_fundamental_agent
from app.agents.llm_client import get_last_llm_usage
from app.agents.news_agent import run_news_agent
from app.agents.report_agent import run_report_generation_agent
from app.agents.risk_agent import run_risk_agent
from app.agents.technical_agent import run_technical_agent
from app.core.config import settings
from app.routers.search import resolve_yfinance_symbol
from app.services.fundamental_analysis import fetch_and_compute_fundamentals
from app.services.market_cache import get_cached_bundle, set_cached_bundle
from app.services.news_service import fetch_stock_news
from app.services.risk_analysis import assess_risk_metrics
from app.services.technical_analysis import analyze_technical_indicators
from app.services.telemetry import record_workflow_run

MAX_AGENT_RETRIES = 1

PERIOD_BARS = {
    "1mo": 22,
    "3mo": 65,
    "6mo": 126,
    "1y": 252,
}


class ResearchWorkflowState(TypedDict, total=False):
    symbol_query: str
    period: str
    resolved: Dict[str, Any]
    yf_symbol: str
    company_name: str
    ohlcv_df: Any
    window_df: Any
    technical: Dict[str, Any]
    fundamentals: Dict[str, Any]
    risk: Dict[str, Any]
    news: List[Dict[str, Any]]
    source_documents: List[Dict[str, Any]]
    agent_outputs: Dict[str, Dict[str, Any]]
    retries: Dict[str, int]
    agents_to_retry: List[str]
    failed_agents: List[str]
    execution_log: List[Dict[str, Any]]
    token_usage: Dict[str, int]
    report: Dict[str, Any]


def _log_step(state: ResearchWorkflowState, node: str, detail: str) -> List[Dict[str, Any]]:
    log = list(state.get("execution_log") or [])
    log.append({
        "node": node,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    return log


def _hash_text(text: str) -> str:
    return hashlib.md5(text.encode("utf-8", errors="ignore")).hexdigest()


def supervisor_plan_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    resolved = resolve_yfinance_symbol(state["symbol_query"])
    yf_symbol = resolved["yfinance_symbol"]
    company_name = resolved["company_name"]
    return {
        "resolved": resolved,
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "retries": {"fundamental": 0, "technical": 0, "news": 0, "risk": 0},
        "agents_to_retry": [],
        "failed_agents": [],
        "agent_outputs": {},
        "execution_log": _log_step(
            state,
            "supervisor_plan",
            f"Planned 4-agent workflow for {yf_symbol} ({state.get('period', '3mo')}).",
        ),
    }


def collect_market_data_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    yf_symbol = state["yf_symbol"]
    company_name = state["company_name"]
    period = state.get("period", "3mo")
    bars = PERIOD_BARS.get(period, 65)
    fetch_period = "2y" if period == "1y" else "1y"
    use_cache = not isinstance(yf.Ticker, MagicMock)
    cached = get_cached_bundle(yf_symbol, period) if use_cache else None

    if cached:
        df = cached["ohlcv_df"]
        window_df = cached["window_df"]
        technical_data = cached["technical"]
        fundamental_data = cached["fundamentals"]
        risk_data = cached["risk"]
        news_data = cached["news"]
        cache_note = " (reused warm market snapshot cache)"
    else:
        df = yf.Ticker(yf_symbol).history(period=fetch_period, interval="1d")
        if df.empty:
            raise ValueError(f"No historical market data returned for {yf_symbol}")

        window_df = df.iloc[-bars:] if len(df) > bars else df

        technical_data = analyze_technical_indicators(df, symbol=yf_symbol, display_bars=bars)
        fundamental_data = fetch_and_compute_fundamentals(yf_symbol)
        risk_data = assess_risk_metrics(window_df, symbol=yf_symbol, fundamentals=fundamental_data)
        news_data = fetch_stock_news(symbol=yf_symbol, company_name=company_name)
        cache_note = ""
        if use_cache:
            set_cached_bundle(
                yf_symbol,
                period,
                {
                    "ohlcv_df": df,
                    "window_df": window_df,
                    "technical": technical_data,
                    "fundamentals": fundamental_data,
                    "risk": risk_data,
                    "news": news_data,
                },
            )

    retrieved_at = datetime.now(timezone.utc).isoformat()
    sources: List[Dict[str, Any]] = [
        {
            "agent_name": "technical",
            "source_type": "yfinance_ohlcv",
            "title": f"{yf_symbol} Daily OHLCV ({period})",
            "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}",
            "published_at": retrieved_at,
            "retrieved_at": retrieved_at,
            "content_hash": _hash_text(f"{yf_symbol}:{technical_data.get('latest_price')}:{len(technical_data.get('chart_data', []))}"),
        },
        {
            "agent_name": "fundamental",
            "source_type": "yfinance_financials",
            "title": f"{yf_symbol} Financial Statements & Ratios",
            "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}/financials",
            "published_at": retrieved_at,
            "retrieved_at": retrieved_at,
            "content_hash": _hash_text(f"{yf_symbol}:{fundamental_data.get('valuation')}"),
        },
    ]
    for item in news_data:
        sources.append({
            "agent_name": "news",
            "source_type": item.get("source_type", "news"),
            "title": item["title"],
            "source_url": item["source_url"],
            "published_at": item.get("published_at"),
            "retrieved_at": retrieved_at,
            "content_hash": _hash_text(f"{item['title']}|{item['source_url']}"),
        })

    return {
        "ohlcv_df": df,
        "window_df": window_df,
        "technical": technical_data,
        "fundamentals": fundamental_data,
        "risk": risk_data,
        "news": news_data,
        "source_documents": sources,
        "execution_log": _log_step(
            state,
            "collect_market_data",
            f"Fetched OHLCV ({len(technical_data.get('chart_data', []))} bars), fundamentals, risk, and {len(news_data)} news items{cache_note}.",
        ),
    }


def _risk_contexts(state: ResearchWorkflowState):
    fund = state["fundamentals"]
    tech = state["technical"]
    news = state["news"]
    return (
        {
            "valuation": fund.get("valuation"),
            "profitability": fund.get("profitability"),
            "financial_stability": fund.get("financial_stability"),
            "growth": fund.get("growth"),
            "data_quality": fund.get("data_quality"),
        },
        {
            "latest_price": tech.get("latest_price"),
            "period_return_pct": tech.get("period_return_pct"),
            "indicators": tech.get("indicators"),
            "signals": tech.get("signals"),
        },
        [{"title": n["title"], "publisher": n["publisher"], "published_at": n.get("published_at")} for n in news[:6]],
    )


def _run_with_usage(fn, *args):
    res = fn(*args)
    return res, get_last_llm_usage()


def _merge_usage(base: Optional[Dict[str, int]], delta: Optional[Dict[str, Any]]) -> Dict[str, int]:
    merged = {
        "input_tokens": int((base or {}).get("input_tokens") or 0),
        "output_tokens": int((base or {}).get("output_tokens") or 0),
        "thought_tokens": int((base or {}).get("thought_tokens") or 0),
        "total_tokens": int((base or {}).get("total_tokens") or 0),
    }
    if delta:
        merged["input_tokens"] += int(delta.get("input_tokens") or 0)
        merged["output_tokens"] += int(delta.get("output_tokens") or 0)
        merged["thought_tokens"] += int(delta.get("thought_tokens") or 0)
        merged["total_tokens"] += int(delta.get("total_tokens") or 0)
    return merged


def run_specialized_agents_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    yf_symbol = state["yf_symbol"]
    r_fund, r_tech, r_news = _risk_contexts(state)

    with ThreadPoolExecutor(max_workers=4) as pool:
        f_fund = pool.submit(_run_with_usage, run_fundamental_agent, state["fundamentals"])
        f_tech = pool.submit(_run_with_usage, run_technical_agent, state["technical"])
        f_news = pool.submit(_run_with_usage, run_news_agent, yf_symbol, state["news"])
        f_risk = pool.submit(_run_with_usage, run_risk_agent, state["risk"], r_fund, r_tech, r_news)

        fund_res, u_fund = f_fund.result()
        tech_res, u_tech = f_tech.result()
        news_res, u_news = f_news.result()
        risk_res, u_risk = f_risk.result()

        outputs = {
            "fundamental": fund_res.model_dump(),
            "technical": tech_res.model_dump(),
            "news": news_res.model_dump(),
            "risk": risk_res.model_dump(),
        }

    usage = state.get("token_usage")
    for u in (u_fund, u_tech, u_news, u_risk):
        usage = _merge_usage(usage, u)

    return {
        "agent_outputs": outputs,
        "token_usage": usage,
        "execution_log": _log_step(
            state,
            "run_specialized_agents",
            "Executed Fundamental, Technical, News, and Risk agents in parallel.",
        ),
    }


def validate_outputs_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    outputs = state.get("agent_outputs") or {}
    retries = dict(state.get("retries") or {})
    to_retry: List[str] = []
    failed: List[str] = []

    for name in ("fundamental", "technical", "news", "risk"):
        out = outputs.get(name) or {}
        status_val = out.get("status", "failed")
        has_content = bool((out.get("report_markdown") or out.get("summary") or "").strip())

        if status_val == "success" and has_content:
            continue
        if name == "news" and status_val == "unavailable":
            # Valid state when zero news articles exist — do not invent news or retry
            failed.append("news (unavailable)")
            continue

        # Only retry transient LLM failures if an API key is configured and retry budget remains
        if settings.gemini_api_key and retries.get(name, 0) < MAX_AGENT_RETRIES:
            to_retry.append(name)
        else:
            failed.append(name)

    detail = (
        f"Validation queued retries for: {to_retry}"
        if to_retry
        else f"Validation complete (degraded/unavailable: {failed or 'none'})."
    )
    return {
        "agents_to_retry": to_retry,
        "failed_agents": failed,
        "execution_log": _log_step(state, "validate_outputs", detail),
    }


def retry_failed_agents_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    to_retry = state.get("agents_to_retry") or []
    outputs = dict(state.get("agent_outputs") or {})
    retries = dict(state.get("retries") or {})
    yf_symbol = state["yf_symbol"]
    r_fund, r_tech, r_news = _risk_contexts(state)

    for name in to_retry:
        retries[name] = retries.get(name, 0) + 1
        if name == "fundamental":
            outputs["fundamental"] = run_fundamental_agent(state["fundamentals"]).model_dump()
        elif name == "technical":
            outputs["technical"] = run_technical_agent(state["technical"]).model_dump()
        elif name == "news":
            outputs["news"] = run_news_agent(yf_symbol, state["news"]).model_dump()
        elif name == "risk":
            outputs["risk"] = run_risk_agent(state["risk"], r_fund, r_tech, r_news).model_dump()

    return {
        "agent_outputs": outputs,
        "retries": retries,
        "agents_to_retry": [],
        "execution_log": _log_step(state, "retry_failed_agents", f"Retried agents: {to_retry}"),
    }


def route_after_validation(state: ResearchWorkflowState) -> str:
    return "retry" if state.get("agents_to_retry") else "report"


def generate_report_node(state: ResearchWorkflowState) -> Dict[str, Any]:
    report = run_report_generation_agent(
        symbol=state["yf_symbol"],
        company_name=state["company_name"],
        period=state.get("period", "3mo"),
        fundamentals=state["fundamentals"],
        technical=state["technical"],
        risk=state["risk"],
        agent_outputs=state.get("agent_outputs") or {},
        failed_agents=state.get("failed_agents") or [],
        source_count=len(state.get("source_documents") or []),
        source_documents=state.get("source_documents") or [],
    ).model_dump()

    usage = _merge_usage(state.get("token_usage"), get_last_llm_usage())
    return {
        "report": report,
        "token_usage": usage,
        "execution_log": _log_step(
            state,
            "generate_report",
            f"Generated consolidated report ({report.get('recommendation')}, status={report.get('status')}).",
        ),
    }


def build_research_graph():
    """Compiles the LangGraph Supervisor StateGraph for stock research."""
    graph = StateGraph(ResearchWorkflowState)
    graph.add_node("supervisor_plan", supervisor_plan_node)
    graph.add_node("collect_market_data", collect_market_data_node)
    graph.add_node("run_specialized_agents", run_specialized_agents_node)
    graph.add_node("validate_outputs", validate_outputs_node)
    graph.add_node("retry_failed_agents", retry_failed_agents_node)
    graph.add_node("generate_report", generate_report_node)

    graph.add_edge(START, "supervisor_plan")
    graph.add_edge("supervisor_plan", "collect_market_data")
    graph.add_edge("collect_market_data", "run_specialized_agents")
    graph.add_edge("run_specialized_agents", "validate_outputs")
    graph.add_conditional_edges(
        "validate_outputs",
        route_after_validation,
        {
            "retry": "retry_failed_agents",
            "report": "generate_report",
        },
    )
    graph.add_edge("retry_failed_agents", "validate_outputs")
    graph.add_edge("generate_report", END)
    return graph.compile()


research_graph = build_research_graph()


def execute_research_workflow(symbol_query: str, period: str = "3mo") -> ResearchWorkflowState:
    """Runs the compiled LangGraph supervisor pipeline end-to-end."""
    t0 = time.perf_counter()
    final_state = research_graph.invoke({
        "symbol_query": symbol_query,
        "period": period,
    })
    total_ms = int((time.perf_counter() - t0) * 1000)
    final_state["total_execution_ms"] = total_ms
    record_workflow_run(
        symbol=(final_state.get("resolved") or {}).get("symbol") or symbol_query.upper(),
        period=period,
        total_ms=total_ms,
        agent_outputs=final_state.get("agent_outputs") or {},
        report=final_state.get("report") or {},
        retries=final_state.get("retries") or {},
        source_count=len(final_state.get("source_documents") or []),
        token_usage=final_state.get("token_usage") or {},
    )
    return final_state
