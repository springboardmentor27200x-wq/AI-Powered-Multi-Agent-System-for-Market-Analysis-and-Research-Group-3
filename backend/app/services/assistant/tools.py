"""Controlled read-only (plus bounded curated refresh) retrieval tools for EquityLens Copilot."""

import datetime
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.api.routes.market_data import _evaluate_market_freshness
from backend.app.core.config import settings
from backend.app.core.logging import logger
from backend.app.db import models
from backend.app.schemas.agents import sanitize_untrusted_text
from backend.app.schemas.assistant import AssistantContextHint
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.data_service import data_service
from backend.app.services.document_collector import evaluate_document_substantive_extraction
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.news_collector import news_collector
from backend.app.services.orchestration.report_comparison import (
    InvalidComparisonError,
    UnauthorizedComparisonError,
    UnreadyComparisonReportError,
    WorkflowComparisonNotFoundError,
    compare_persisted_reports,
)
from backend.app.services.orchestration.workflow_persistence import list_workflows_for_user
from backend.app.services.research_persistence_service import (
    normalize_analysis_period,
    research_persistence_service,
)
from backend.app.services.stock_comparison import (
    InvalidStockComparisonError,
    StockComparisonNotFoundError,
    build_company_comparison,
)
from backend.app.services.stock_search import stock_search_service


class UnauthorizedContextError(PermissionError):
    """Raised when a user supplies a workflow_id or result_id belonging to another user."""


class InvalidContextError(ValueError):
    """Raised when a referenced stock, workflow, or result does not exist."""


ALLOWED_METRIC_IDS = frozenset({
    "revenue_growth",
    "net_income_growth",
    "gross_profit_margin",
    "operating_margin",
    "net_profit_margin",
    "roe",
    "roa",
    "debt_to_equity",
    "current_ratio",
    "pe_ratio",
    "pb_ratio",
    "fundamental_verdict",
    "fundamental_score",
    "missing_provisional_metrics",
    "close_price",
    "sma_20",
    "sma_50",
    "sma_200",
    "ema_20",
    "rsi_14",
    "macd",
    "macd_hist",
    "support_50d",
    "resistance_50d",
    "volatility_20d",
    "technical_bias",
    "chart_trend",
    "sentiment_score",
    "sentiment_label",
    "news_coverage",
    "corporate_events",
    "news_article",
    "risk_score",
    "risk_level",
    "max_drawdown",
    "var_95_daily",
    "risk_contributors",
    "cross_agent_divergences",
    "stress_scenarios",
    "executive_summary",
    "research_conclusion",
    "cross_agent_findings",
    "data_limitations",
    "supporting_evidence",
    "report_summary",
    "report_comparison",
    "financial_document",
    "company_comparison",
    "price_performance_diff",
    "profitability_diff",
    "risk_diff",
    "benchmark_performance",
    "missing_comparison_metrics",
})


_GLOSSARY: Dict[str, Dict[str, str]] = {
    "rsi": {
        "term": "Wilder's Relative Strength Index (RSI 14)",
        "definition": "Momentum oscillator measuring the speed and magnitude of closing price changes over a 14-session lookback window on a 0 to 100 scale.",
        "plain_english": "Shows whether recent upward or downward price moves have been unusually strong compared with the previous 14 sessions.",
        "formula": "RSI = 100 - [100 / (1 + Average_Gain_14 / Average_Loss_14)] using Wilder smoothing",
        "interpretation": "In classical technical analysis, readings above 70 indicate stretched upside momentum (overbought zone), readings below 30 indicate oversold conditions, and 30–70 reflects neutral momentum.",
    },
    "rsi 14": {
        "term": "Wilder's Relative Strength Index (RSI 14)",
        "definition": "Momentum oscillator measuring the speed and magnitude of closing price changes over a 14-session lookback window on a 0 to 100 scale.",
        "plain_english": "Shows whether recent upward or downward price moves have been unusually strong compared with the previous 14 sessions.",
        "formula": "RSI = 100 - [100 / (1 + Average_Gain_14 / Average_Loss_14)] using Wilder smoothing",
        "interpretation": "Readings above 70 suggest overbought momentum, below 30 suggest oversold momentum, and 30–70 indicates neutral momentum.",
    },
    "macd": {
        "term": "Moving Average Convergence Divergence (MACD 12/26/9)",
        "definition": "Trend-following momentum indicator subtracting the 26-period Exponential Moving Average (EMA 26) from the 12-period EMA (EMA 12), plotted alongside a 9-period EMA signal line.",
        "plain_english": "Compares short-term price momentum against medium-term momentum to spot strengthening or weakening trends.",
        "formula": "MACD = EMA(12) - EMA(26); Signal = EMA(9, MACD); Histogram = MACD - Signal",
        "interpretation": "MACD above the signal line indicates positive short-term momentum divergence; below indicates negative momentum divergence.",
    },
    "sma": {
        "term": "Simple Moving Average (SMA 20 / 50 / 200)",
        "definition": "Unweighted arithmetic mean of closing prices over 20, 50, or 200 trading sessions.",
        "plain_english": "Smooths out daily noise to show the average closing price over a fixed number of trading days.",
        "formula": "SMA(N) = Sum(Close_i for last N sessions) / N",
        "interpretation": "SMA 50 crossing above SMA 200 is a Golden Cross; SMA 50 crossing below SMA 200 is a Death Cross.",
    },
    "ema": {
        "term": "Exponential Moving Average (EMA 12 / 26)",
        "definition": "Weighted moving average giving greater emphasis to more recent closing prices than older sessions.",
        "plain_english": "Reacts faster to recent price changes than a Simple Moving Average.",
        "formula": "EMA_t = Close_t * k + EMA_{t-1} * (1 - k), where k = 2 / (N + 1)",
        "interpretation": "Used directly inside MACD (12/26) and short-horizon trend tracking.",
    },
    "roe": {
        "term": "Return on Equity (ROE)",
        "definition": "Net Income attributable to shareholders divided by average (or closing fallback) Shareholders' Equity, expressed as a percentage.",
        "plain_english": "Shows how many rupees of net profit a company generates for every ₹100 of shareholders' equity capital.",
        "formula": "ROE (%) = (Net Income / Average Shareholders' Equity) * 100",
        "interpretation": "Measures profitability generated per unit of shareholder equity. Requires compatible consolidated/parent-attributable accounting scope.",
    },
    "roa": {
        "term": "Return on Assets (ROA)",
        "definition": "Net Income divided by average (or closing fallback) Total Assets, expressed as a percentage.",
        "plain_english": "Shows how efficiently total company assets (equity plus debt-funded assets) generate net profit.",
        "formula": "ROA (%) = (Net Income / Average Total Assets) * 100",
        "interpretation": "Indicates asset productivity; marked provisional if net income and consolidated assets have accounting-scope mismatch.",
    },
    "debt-to-equity": {
        "term": "Debt-to-Equity Ratio (D/E)",
        "definition": "Total Debt divided by Total Shareholders' Equity.",
        "plain_english": "Compares borrowed funds against owner equity to indicate financial leverage.",
        "formula": "Debt-to-Equity = Total Debt / Total Shareholders' Equity",
        "interpretation": "Measures financial leverage relative to equity capital. Optimal levels differ across sectors (e.g., capital-intensive vs IT services).",
    },
    "debt to equity": {
        "term": "Debt-to-Equity Ratio (D/E)",
        "definition": "Total Debt divided by Total Shareholders' Equity.",
        "plain_english": "Compares borrowed funds against owner equity to indicate financial leverage.",
        "formula": "Debt-to-Equity = Total Debt / Total Shareholders' Equity",
        "interpretation": "Measures financial leverage relative to equity capital.",
    },
    "current ratio": {
        "term": "Current Ratio",
        "definition": "Current Assets divided by Current Liabilities.",
        "plain_english": "Tests whether near-term assets (cash, receivables, inventory) cover bills due within 12 months.",
        "formula": "Current Ratio = Current Assets / Current Liabilities",
        "interpretation": "Measures short-term liquidity coverage of obligations due within 12 months.",
    },
    "p/e": {
        "term": "Price-to-Earnings Ratio (P/E)",
        "definition": "Latest closing market price per share divided by trailing twelve-month (TTM) or annual diluted Earnings Per Share (EPS).",
        "plain_english": "Shows how many rupees the market currently prices for every ₹1 of annual company earnings per share.",
        "formula": "P/E = Latest Close Price / EPS (TTM or Annual fallback)",
        "interpretation": "Market valuation multiple relative to earnings. Unavailable when EPS is zero or negative.",
    },
    "pe ratio": {
        "term": "Price-to-Earnings Ratio (P/E)",
        "definition": "Latest closing market price per share divided by TTM or annual EPS.",
        "plain_english": "Shows the price multiple paid per ₹1 of annual earnings per share.",
        "formula": "P/E = Latest Close Price / EPS",
        "interpretation": "Market valuation multiple relative to earnings; requires positive EPS.",
    },
    "p/b": {
        "term": "Price-to-Book Ratio (P/B)",
        "definition": "Latest closing market price per share divided by Book Value Per Share (BVPS).",
        "plain_english": "Compares a stock's share price against its accounting net assets per share.",
        "formula": "P/B = Latest Close Price / Book Value Per Share",
        "interpretation": "Compares market valuation against accounting net book value.",
    },
    "operating margin": {
        "term": "Operating Profit Margin",
        "definition": "Operating Income (EBIT) divided by Total Revenue, expressed as a percentage.",
        "plain_english": "Measures the share of revenue kept as profit from core business operations before interest and taxes.",
        "formula": "Operating Margin (%) = (Operating Income / Total Revenue) * 100",
        "interpretation": "Reflects core operating cost efficiency across compatible reporting periods.",
    },
    "net profit margin": {
        "term": "Net Profit Margin",
        "definition": "Net Income divided by Total Revenue, expressed as a percentage.",
        "plain_english": "Shows how many paise of final bottom-line profit remain out of every rupee of sales.",
        "formula": "Net Margin (%) = (Net Income / Total Revenue) * 100",
        "interpretation": "Captures bottom-line profitability after operating expenses, interest, and taxes.",
    },
    "ttm": {
        "term": "Trailing Twelve Months (TTM)",
        "definition": "Financial metric methodology summing 4 consecutive compatible quarterly flow periods for income-statement items while retaining latest point-in-time balance sheet figures.",
        "plain_english": "Adds the most recent four quarters of revenue and profit together so ratios stay up-to-date between annual reports.",
        "formula": "TTM Flow Metric = Sum(Q_t, Q_{t-1}, Q_{t-2}, Q_{t-3})",
        "interpretation": "Provides a current annualized view between annual fiscal year filings.",
    },
    "var": {
        "term": "95% Daily Historical Value at Risk (VaR)",
        "definition": "5th percentile of daily historical percentage returns over the analysis window.",
        "plain_english": "Estimates the single-day historical loss threshold exceeded on roughly 5% (1 in 20) of past trading days in the window.",
        "formula": "Daily VaR (95%) = Percentile_5(Daily Returns)",
        "interpretation": "Represents a historical single-day downside tail threshold; it is a backward-looking empirical statistic, not a guaranteed loss bound.",
    },
    "value at risk": {
        "term": "95% Daily Historical Value at Risk (VaR)",
        "definition": "5th percentile of daily historical returns over the analysis window.",
        "plain_english": "Historical single-day downside tail threshold observed across the worst 5% of past sessions.",
        "formula": "Daily VaR (95%) = Percentile_5(Daily Returns)",
        "interpretation": "Historical tail risk metric; not a forward guarantee.",
    },
    "drawdown": {
        "term": "Maximum Historical Drawdown",
        "definition": "Largest peak-to-trough percentage decline observed in closing prices over the analyzed trading period.",
        "plain_english": "Measures the worst historical drop from a prior high price to a subsequent low before recovery.",
        "formula": "Max Drawdown (%) = Min[(Close_t - Running_Peak_t) / Running_Peak_t] * 100",
        "interpretation": "Measures historical downside severity experienced from a prior peak.",
    },
    "maximum drawdown": {
        "term": "Maximum Historical Drawdown",
        "definition": "Largest peak-to-trough percentage decline observed in closing prices over the analyzed trading period.",
        "plain_english": "Measures the worst historical peak-to-trough price drop within the selected horizon.",
        "formula": "Max Drawdown (%) = Min[(Close_t - Running_Peak_t) / Running_Peak_t] * 100",
        "interpretation": "Captures worst observed historical decline severity.",
    },
    "volatility": {
        "term": "Annualized Historical Volatility",
        "definition": "Sample standard deviation of daily returns multiplied by sqrt(252) trading days.",
        "plain_english": "Quantifies how widely a stock's daily price has fluctuated over time on an annualized scale.",
        "formula": "Annualized Volatility (%) = StdDev(Daily Returns) * sqrt(252) * 100",
        "interpretation": "Captures annualized historical price dispersion.",
    },
    "sentiment": {
        "term": "Composite News Sentiment Score",
        "definition": "Time-weighted deterministic score normalized between -1.0 (negative) and +1.0 (positive) across deduplicated, relevance-verified financial news articles.",
        "plain_english": "Aggregates positive vs cautious financial news tone with greater weight on recent verified articles.",
        "formula": "Normalized weighted score in [-1.0, +1.0] across eligible company articles",
        "interpretation": "Values near 0 (-0.15 to +0.15) map to NEUTRAL sentiment.",
    },
}

_APP_HELP: Dict[str, str] = {
    "overview": "Overview summarizes your active security, quick company lookup, and direct links to all four specialist research agents and Comprehensive Research.",
    "stock_explorer": "Stock Explorer searches validated NSE/BSE symbols, lets you select the active workspace security, and supports adding companies directly to your Watchlist.",
    "watchlist": "Personal Stock Watchlist tracks your saved NSE/BSE equities with stored end-of-day closes, daily changes, and data freshness badges without launching automated research.",
    "market_data": "Market Data provides interactive candlestick/line charts, volume, SMA 20/50/200 overlays, period selectors (1M to 5Y), and historical OHLCV tables.",
    "comprehensive_research": "Comprehensive Research coordinates the four LangGraph specialist agents in parallel plus Risk & Supervisor synthesis, PDF download, Evidence & Data Quality Centre, and the Execution Observatory.",
    "research_history": "Research History lists your saved individual agent analyses and comprehensive multi-agent reports so you can reopen exact immutable historical snapshots or download PDFs.",
    "compare_reports": "Report Comparison deterministically compares two persisted comprehensive research reports for the same company.",
    "compare_stocks": "Compare Companies visually benchmarks two distinct NSE/BSE equities across normalized price performance, NIFTY 50 relative return, drawdown, risk, and compatible financial metrics.",
}


def get_company_context(
    db: Session,
    user: models.User,
    hint: Optional[AssistantContextHint],
) -> Dict[str, Any]:
    """
    Resolves authoritative company, workflow/result snapshot, and period strictly on the backend.
    Enforces ownership checks on workflow_id, result_id, and user last_selected_stock.
    """
    h = hint or AssistantContextHint()
    is_admin = (user.role or "").upper() == "ADMIN"

    resolved_wf: Optional[models.WorkflowExecution] = None
    resolved_sec_wf: Optional[models.WorkflowExecution] = None
    resolved_result: Optional[models.AgentResult] = None
    resolved_stock: Optional[models.Stock] = None
    resolved_doc: Optional[models.FinancialDocument] = None
    snapshot_mode = "LIVE_WORKSPACE"
    resolved_period = normalize_analysis_period(h.analysis_period or "1y")
    is_historical = bool(h.is_historical)

    # 0. Strict metric_id allowlist check (reject fabricated metric identifiers)
    resolved_metric_id: Optional[str] = None
    if h.metric_id and h.metric_id.strip():
        cand_metric = h.metric_id.strip().lower()
        if cand_metric not in ALLOWED_METRIC_IDS:
            raise InvalidContextError(f"Unsupported metric identifier '{h.metric_id}'.")
        resolved_metric_id = cand_metric

    # 1. Validate workflow_id if supplied
    if h.workflow_id and h.workflow_id.strip():
        wf_clean = h.workflow_id.strip()
        wf = (
            db.query(models.WorkflowExecution)
            .filter(models.WorkflowExecution.workflow_id == wf_clean)
            .first()
        )
        if not wf:
            raise InvalidContextError(f"Referenced research workflow '{wf_clean}' was not found.")
        if wf.user_id != user.id and not is_admin:
            raise UnauthorizedContextError("Access denied to another user's research workflow.")
        resolved_wf = wf
        resolved_stock = db.query(models.Stock).filter(models.Stock.id == wf.stock_id).first()
        resolved_period = normalize_analysis_period(wf.analysis_period or resolved_period)
        snapshot_mode = "HISTORICAL_WORKFLOW"
        is_historical = True

    # 2. Validate secondary_workflow_id if supplied (for two-report comparison)
    if h.secondary_workflow_id and h.secondary_workflow_id.strip():
        sec_clean = h.secondary_workflow_id.strip()
        sec_wf = (
            db.query(models.WorkflowExecution)
            .filter(models.WorkflowExecution.workflow_id == sec_clean)
            .first()
        )
        if not sec_wf:
            raise InvalidContextError(f"Referenced comparison workflow '{sec_clean}' was not found.")
        if sec_wf.user_id != user.id and not is_admin:
            raise UnauthorizedContextError("Access denied to another user's comparison workflow.")
        if resolved_wf and sec_wf.stock_id != resolved_wf.stock_id:
            raise InvalidContextError("Both comparison workflows must belong to the same company.")
        resolved_sec_wf = sec_wf
        if resolved_stock is None:
            resolved_stock = db.query(models.Stock).filter(models.Stock.id == sec_wf.stock_id).first()
        is_historical = True
        snapshot_mode = "HISTORICAL_REPORT_COMPARISON"

    # 2b. Validate result_id if supplied (only if workflow_id didn't already anchor)
    if h.result_id is not None:
        row = (
            db.query(models.AgentResult, models.ResearchTask)
            .join(models.ResearchTask, models.AgentResult.research_task_id == models.ResearchTask.id)
            .filter(models.AgentResult.id == h.result_id)
            .first()
        )
        if not row:
            raise InvalidContextError(f"Referenced research result #{h.result_id} was not found.")
        res_obj, task_obj = row
        if task_obj.user_id != user.id and not is_admin:
            raise UnauthorizedContextError("Access denied to another user's research result.")
        resolved_result = res_obj
        if resolved_stock is None:
            resolved_stock = db.query(models.Stock).filter(models.Stock.id == res_obj.stock_id).first()
        if res_obj.analysis_period:
            resolved_period = normalize_analysis_period(res_obj.analysis_period)
        if not resolved_wf:
            snapshot_mode = "HISTORICAL_RESULT"
        is_historical = True

    # 3. Validate stock_id hint (only if workflow/result did not already resolve an authoritative stock)
    if resolved_stock is None and h.stock_id is not None:
        st = db.query(models.Stock).filter(models.Stock.id == h.stock_id).first()
        if not st:
            raise InvalidContextError(f"Stock ID {h.stock_id} was not found.")
        if getattr(st, "instrument_type", "EQUITY") != "EQUITY":
            raise InvalidContextError(f"Instrument ID {h.stock_id} is a market index rather than a researchable equity.")
        resolved_stock = st

    # 3a. Validate optional comparison_stock_id for Stock-to-Stock Comparison Copilot
    resolved_comp_stock: Optional[models.Stock] = None
    if h.comparison_stock_id is not None:
        cst = db.query(models.Stock).filter(models.Stock.id == h.comparison_stock_id).first()
        if not cst:
            raise InvalidContextError(f"Comparison company stock_id={h.comparison_stock_id} was not found.")
        if getattr(cst, "instrument_type", "EQUITY") != "EQUITY":
            raise InvalidContextError("Market indices cannot be selected as a comparison company.")
        if resolved_stock and cst.id == resolved_stock.id:
            raise InvalidContextError("Cannot compare a company against itself.")
        resolved_comp_stock = cst

    # 3b. Validate document_id if supplied
    if h.document_id is not None:
        doc_row = (
            db.query(models.FinancialDocument)
            .filter(models.FinancialDocument.id == h.document_id)
            .first()
        )
        if not doc_row:
            raise InvalidContextError(f"Referenced financial document #{h.document_id} was not found.")
        if resolved_stock is not None and doc_row.stock_id != resolved_stock.id:
            raise InvalidContextError("Referenced document does not belong to the active company.")
        if resolved_stock is None:
            resolved_stock = db.query(models.Stock).filter(models.Stock.id == doc_row.stock_id).first()
        resolved_doc = doc_row

    # 4. Fallback to authenticated user's persisted active workspace selection
    if resolved_stock is None and user.last_selected_stock_id is not None:
        resolved_stock = (
            db.query(models.Stock)
            .filter(models.Stock.id == user.last_selected_stock_id)
            .first()
        )

    return {
        "page_id": (h.page_id or "overview").strip()[:64],
        "user_id": user.id,
        "stock_id": resolved_stock.id if resolved_stock else None,
        "ticker": resolved_stock.ticker if resolved_stock else None,
        "company_name": resolved_stock.name if resolved_stock else None,
        "exchange": resolved_stock.exchange if resolved_stock else None,
        "sector": resolved_stock.sector if resolved_stock else None,
        "currency": (resolved_stock.currency if resolved_stock and resolved_stock.currency else "INR"),
        "comparison_stock_id": resolved_comp_stock.id if resolved_comp_stock else None,
        "comparison_ticker": resolved_comp_stock.ticker if resolved_comp_stock else None,
        "comparison_company_name": resolved_comp_stock.name if resolved_comp_stock else None,
        "analysis_period": resolved_period,
        "workflow_id": resolved_wf.workflow_id if resolved_wf else None,
        "secondary_workflow_id": resolved_sec_wf.workflow_id if resolved_sec_wf else None,
        "result_id": resolved_result.id if resolved_result else None,
        "result_agent_type": resolved_result.agent_type if resolved_result else None,
        "metric_id": resolved_metric_id,
        "document_id": resolved_doc.id if resolved_doc else None,
        "is_historical": is_historical,
        "snapshot_mode": snapshot_mode,
        "snapshot_id": (
            resolved_wf.workflow_input_snapshot_id
            if resolved_wf
            else (resolved_result.input_version if resolved_result else None)
        ),
        "report_generated_at": (
            resolved_wf.report_generated_at.isoformat()
            if resolved_wf and resolved_wf.report_generated_at
            else (
                resolved_result.created_at.isoformat()
                if resolved_result and resolved_result.created_at
                else None
            )
        ),
        "_workflow_row": resolved_wf,
        "_secondary_workflow_row": resolved_sec_wf,
        "_result_row": resolved_result,
        "_stock_row": resolved_stock,
        "_comparison_stock_row": resolved_comp_stock,
        "_document_row": resolved_doc,
    }


def _extract_historical_section(auth_ctx: Dict[str, Any], section_key: str, agent_type: str) -> Optional[Dict[str, Any]]:
    wf: Optional[models.WorkflowExecution] = auth_ctx.get("_workflow_row")
    if wf and isinstance(wf.consolidated_report, dict):
        return {
            "source_mode": "HISTORICAL_WORKFLOW_REPORT",
            "workflow_id": wf.workflow_id,
            "snapshot_id": wf.workflow_input_snapshot_id,
            "generated_at": wf.report_generated_at.isoformat() if wf.report_generated_at else None,
            "data": wf.consolidated_report.get(section_key) or {},
            "company_and_context": wf.consolidated_report.get("company_and_context") or {},
            "conflicts": wf.detected_conflicts or [],
        }

    res_row: Optional[models.AgentResult] = auth_ctx.get("_result_row")
    if res_row and str(res_row.agent_type or "").upper() == agent_type:
        return {
            "source_mode": "HISTORICAL_AGENT_SNAPSHOT",
            "result_id": res_row.id,
            "snapshot_id": res_row.input_version,
            "generated_at": res_row.created_at.isoformat() if res_row.created_at else None,
            "data": dict(res_row.analysis_output or {}),
        }
    return None


def get_financial_metrics(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    prefer_deterministic: bool = False,
) -> Dict[str, Any]:
    hist = _extract_historical_section(auth_ctx, "fundamental_analysis", "FUNDAMENTAL")
    if hist:
        return {"tool": "get_financial_metrics", **hist}

    stock_id = auth_ctx.get("stock_id")
    if not stock_id:
        return {"tool": "get_financial_metrics", "status": "NO_COMPANY", "data": {}}

    if prefer_deterministic:
        data = fundamental_agent.compute_deterministic_snapshot(db, stock_id)
    else:
        data = fundamental_agent.analyze(
            db,
            stock_id,
            session_id=f"user-{user.id}",
            force_refresh=False,
            user_id=user.id,
            analysis_period=auth_ctx["analysis_period"],
        )
    return {
        "tool": "get_financial_metrics",
        "source_mode": "DETERMINISTIC_SNAPSHOT_FAST_PATH" if prefer_deterministic else "WORKSPACE_AGENT_ANALYSIS",
        "snapshot_id": data.get("input_version") or (data.get("agent_contract") or {}).get("input_snapshot_id"),
        "generated_at": data.get("generated_at"),
        "data": data,
    }


def get_market_indicators(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    prefer_deterministic: bool = False,
) -> Dict[str, Any]:
    hist = _extract_historical_section(auth_ctx, "technical_analysis", "TECHNICAL")
    if hist:
        return {"tool": "get_market_indicators", **hist}

    stock_id = auth_ctx.get("stock_id")
    if not stock_id:
        return {"tool": "get_market_indicators", "status": "NO_COMPANY", "data": {}}

    period = auth_ctx["analysis_period"]
    if prefer_deterministic:
        data = technical_agent.compute_deterministic_snapshot(db, stock_id, analysis_period=period)
    else:
        data = technical_agent.analyze(
            db,
            stock_id,
            session_id=f"user-{user.id}",
            force_refresh=False,
            user_id=user.id,
            analysis_period=period,
        )
    summary = market_data_collector.compute_summary(db, stock_id)
    freshness = _evaluate_market_freshness(
        summary.get("latest_trading_date"),
        summary.get("retrieved_at"),
        datetime.datetime.now(datetime.timezone.utc),
    )
    return {
        "tool": "get_market_indicators",
        "source_mode": "DETERMINISTIC_SNAPSHOT_FAST_PATH" if prefer_deterministic else "WORKSPACE_AGENT_ANALYSIS",
        "analysis_period": period,
        "snapshot_id": data.get("input_version") or (data.get("agent_contract") or {}).get("input_snapshot_id"),
        "generated_at": data.get("generated_at"),
        "market_summary": {
            "latest_price": summary.get("latest_price"),
            "latest_trading_date": str(summary.get("latest_trading_date")) if summary.get("latest_trading_date") else None,
            "freshness": freshness,
        },
        "data": data,
    }


def get_risk_assessment(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    prefer_deterministic: bool = False,
) -> Dict[str, Any]:
    hist = _extract_historical_section(auth_ctx, "risk_assessment", "RISK")
    if hist:
        # Also enrich with linked RISK child breakdown if workflow has linked_result_ids["RISK"]
        wf: Optional[models.WorkflowExecution] = auth_ctx.get("_workflow_row")
        risk_rid = (wf.linked_result_ids or {}).get("RISK") if wf else None
        if risk_rid:
            risk_row = db.query(models.AgentResult).filter(models.AgentResult.id == risk_rid).first()
            if risk_row and isinstance(risk_row.analysis_output, dict):
                hist["linked_agent_detail"] = {
                    "risk_breakdown": risk_row.analysis_output.get("risk_breakdown"),
                    "conflicts": risk_row.analysis_output.get("conflicts"),
                    "deterministic_classification": risk_row.analysis_output.get("deterministic_classification"),
                }
        return {"tool": "get_risk_assessment", **hist}

    stock_id = auth_ctx.get("stock_id")
    if not stock_id:
        return {"tool": "get_risk_assessment", "status": "NO_COMPANY", "data": {}}

    if prefer_deterministic:
        data = risk_agent.compute_deterministic_snapshot(db, stock_id, analysis_period=auth_ctx["analysis_period"])
    else:
        data = risk_agent.analyze(
            db,
            stock_id,
            session_id=f"user-{user.id}",
            force_refresh=False,
            user_id=user.id,
            analysis_period=auth_ctx["analysis_period"],
        )
    return {
        "tool": "get_risk_assessment",
        "source_mode": "DETERMINISTIC_SNAPSHOT_FAST_PATH" if prefer_deterministic else "WORKSPACE_AGENT_ANALYSIS",
        "snapshot_id": data.get("input_version") or (data.get("agent_contract") or {}).get("input_snapshot_id"),
        "generated_at": data.get("generated_at"),
        "data": data,
    }


def get_news_sentiment(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    prefer_deterministic: bool = False,
) -> Dict[str, Any]:
    hist = _extract_historical_section(auth_ctx, "news_and_sentiment_analysis", "NEWS_SENTIMENT")
    if hist:
        wf: Optional[models.WorkflowExecution] = auth_ctx.get("_workflow_row")
        if wf and isinstance(wf.consolidated_report, dict):
            ev_block = wf.consolidated_report.get("evidence_and_limitations") or {}
            src_tr = ev_block.get("source_transparency") or {}
            hist["news_articles"] = ((src_tr.get("news_articles_analyzed") or {}).get("items") or [])[:6]
        return {"tool": "get_news_sentiment", **hist}

    stock_id = auth_ctx.get("stock_id")
    if not stock_id:
        return {"tool": "get_news_sentiment", "status": "NO_COMPANY", "data": {}}

    if prefer_deterministic:
        data = news_sentiment_agent.compute_deterministic_snapshot(db, stock_id)
    else:
        data = news_sentiment_agent.analyze(
            db,
            stock_id,
            session_id=f"user-{user.id}",
            force_refresh=False,
            user_id=user.id,
            analysis_period=auth_ctx["analysis_period"],
        )
    return {
        "tool": "get_news_sentiment",
        "source_mode": "DETERMINISTIC_SNAPSHOT_FAST_PATH" if prefer_deterministic else "WORKSPACE_AGENT_ANALYSIS",
        "snapshot_id": data.get("input_version") or (data.get("agent_contract") or {}).get("input_snapshot_id"),
        "generated_at": data.get("generated_at"),
        "data": data,
    }


def get_consolidated_report(db: Session, user: models.User, auth_ctx: Dict[str, Any]) -> Dict[str, Any]:
    wf: Optional[models.WorkflowExecution] = auth_ctx.get("_workflow_row")
    if not wf and auth_ctx.get("stock_id"):
        wf = (
            db.query(models.WorkflowExecution)
            .filter(
                models.WorkflowExecution.user_id == user.id,
                models.WorkflowExecution.stock_id == auth_ctx["stock_id"],
                models.WorkflowExecution.is_report_persisted.is_(True),
            )
            .order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
            .first()
        )
    if not wf or not isinstance(wf.consolidated_report, dict):
        return {
            "tool": "get_consolidated_report",
            "status": "NOT_FOUND",
            "message": "No persisted comprehensive research report was found for this user and company.",
            "data": {},
        }
    return {
        "tool": "get_consolidated_report",
        "source_mode": "HISTORICAL_WORKFLOW_REPORT" if auth_ctx.get("is_historical") else "LATEST_PERSISTED_REPORT",
        "workflow_id": wf.workflow_id,
        "snapshot_id": wf.workflow_input_snapshot_id,
        "analysis_period": wf.analysis_period,
        "generated_at": wf.report_generated_at.isoformat() if wf.report_generated_at else wf.created_at.isoformat(),
        "data": wf.consolidated_report,
    }


def get_historical_research(db: Session, user: models.User, auth_ctx: Dict[str, Any]) -> Dict[str, Any]:
    stock_id = auth_ctx.get("stock_id")
    workflows, wf_total = list_workflows_for_user(db, user_id=user.id, stock_id=stock_id, limit=5, offset=0)
    agent_items, ag_total = research_persistence_service.list_saved_research(
        db,
        user_id=user.id,
        stock_id=stock_id,
        limit=6,
        offset=0,
    )
    return {
        "tool": "get_historical_research",
        "total_workflows": wf_total,
        "total_agent_results": ag_total,
        "workflows": [
            {
                "workflow_id": w.get("workflow_id"),
                "ticker": w.get("ticker"),
                "analysis_period": w.get("analysis_period"),
                "execution_status": w.get("execution_status"),
                "report_generated_at": w.get("report_generated_at") or w.get("created_at"),
                "summary_classifications": (
                    (w.get("consolidated_report") or {}).get("executive_summary", {}).get("agent_classifications")
                    if isinstance(w.get("consolidated_report"), dict)
                    else None
                ),
            }
            for w in workflows
        ],
        "agent_results": agent_items[:6],
    }


def _find_secondary_stock(db: Session, primary_stock_id: Optional[int], message: str) -> Tuple[Optional[models.Stock], Optional[str]]:
    msg_upper = (message or "").upper()
    msg_lower = (message or "").lower()

    # Search existing stocks in DB first
    stocks = db.query(models.Stock).all()
    for st in stocks:
        if primary_stock_id and st.id == primary_stock_id:
            continue
        if st.ticker.upper() in msg_upper or st.name.lower() in msg_lower:
            return st, None
        # Check short company name words (e.g. 'Reliance', 'Infosys')
        first_word = st.name.split()[0].lower() if st.name else ""
        if len(first_word) >= 4 and first_word in msg_lower:
            return st, None

    # Fallback check in validated master symbol list without creating DB row or running research
    for item in stock_search_service._master_symbols:
        ticker = str(item.get("ticker", "")).upper()
        name = str(item.get("name", ""))
        first_word = name.split()[0].lower() if name else ""
        if (ticker and ticker in msg_upper) or (name and name.lower() in msg_lower) or (len(first_word) >= 4 and first_word in msg_lower):
            if primary_stock_id:
                prim = db.query(models.Stock).filter(models.Stock.id == primary_stock_id).first()
                if prim and prim.ticker.upper() == ticker:
                    continue
            return None, f"{name} ({ticker})"
    return None, None


def _summarize_stored_company_for_comparison(db: Session, user_id: int, stock: models.Stock, target_period: str) -> Dict[str, Any]:
    wf = (
        db.query(models.WorkflowExecution)
        .filter(
            models.WorkflowExecution.user_id == user_id,
            models.WorkflowExecution.stock_id == stock.id,
            models.WorkflowExecution.is_report_persisted.is_(True),
        )
        .order_by(desc(models.WorkflowExecution.created_at))
        .first()
    )
    summary_price = market_data_collector.compute_summary(db, stock.id)
    out: Dict[str, Any] = {
        "ticker": stock.ticker,
        "company_name": stock.name,
        "sector": stock.sector,
        "currency": stock.currency or "INR",
        "latest_price": summary_price.get("latest_price"),
        "latest_trading_date": str(summary_price.get("latest_trading_date")) if summary_price.get("latest_trading_date") else None,
        "has_persisted_workflow": False,
        "compatible_period": False,
    }
    if wf and isinstance(wf.consolidated_report, dict):
        rep = wf.consolidated_report
        out["has_persisted_workflow"] = True
        out["workflow_id"] = wf.workflow_id
        out["analysis_period"] = wf.analysis_period
        out["compatible_period"] = (wf.analysis_period == target_period)
        out["report_generated_at"] = wf.report_generated_at.isoformat() if wf.report_generated_at else None
        out["fundamental_verdict"] = (rep.get("fundamental_analysis") or {}).get("verdict")
        out["fundamental_reporting_period"] = (rep.get("fundamental_analysis") or {}).get("reporting_period")
        out["key_ratios"] = (rep.get("fundamental_analysis") or {}).get("key_ratios")
        out["technical_bias"] = (rep.get("technical_analysis") or {}).get("bias")
        out["technical_indicators"] = (rep.get("technical_analysis") or {}).get("indicators")
        out["risk_level"] = (rep.get("risk_assessment") or {}).get("risk_level")
        out["risk_score"] = (rep.get("risk_assessment") or {}).get("risk_score")
        out["sentiment"] = (rep.get("news_and_sentiment_analysis") or {}).get("overall_sentiment")
    else:
        # Check stored FinancialMetric rows if any exist cleanly without running Gemini
        fin_rows = (
            db.query(models.FinancialMetric)
            .filter(models.FinancialMetric.stock_id == stock.id)
            .order_by(desc(models.FinancialMetric.period_end))
            .limit(12)
            .all()
        )
        out["stored_metric_rows"] = len(fin_rows)
        out["latest_stored_metrics"] = {
            f"{r.metric_name} ({r.period_end or r.period_type})": float(r.metric_value) if r.metric_value is not None else None
            for r in fin_rows[:6]
        }
    return out


def compare_stored_company_research(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    user_message: str,
) -> Dict[str, Any]:
    primary_stock: Optional[models.Stock] = auth_ctx.get("_stock_row")
    if not primary_stock:
        return {
            "tool": "compare_stored_company_research",
            "status": "NO_PRIMARY_COMPANY",
            "message": "No primary company selected for comparison.",
        }

    # Explicit two-company visual workspace comparison (comparison_stock_id validated on backend)
    comp_stock_id = auth_ctx.get("comparison_stock_id")
    target_period = auth_ctx["analysis_period"]
    if target_period not in ("1mo", "3mo", "6mo", "1y"):
        target_period = "1y"

    if comp_stock_id is not None:
        try:
            comp_payload = build_company_comparison(
                db=db,
                user_id=user.id,
                stock_a_id=primary_stock.id,
                stock_b_id=comp_stock_id,
                period=target_period,
                include_benchmark=True,
            )
            return {
                "tool": "compare_stored_company_research",
                "status": "OK",
                "comparison_type": "STOCK_TO_STOCK_DETERMINISTIC",
                **comp_payload,
            }
        except (StockComparisonNotFoundError, InvalidStockComparisonError) as exc:
            return {
                "tool": "compare_stored_company_research",
                "status": "UNAVAILABLE",
                "message": str(exc),
            }

    sec_stock, master_only_label = _find_secondary_stock(db, primary_stock.id, user_message)
    if sec_stock is None:
        return {
            "tool": "compare_stored_company_research",
            "status": "SECONDARY_NOT_STORED",
            "primary_company": primary_stock.name,
            "secondary_candidate": master_only_label,
            "message": (
                f"{master_only_label} has not been added to stored research in your workspace yet. EquityLens Copilot does not automatically launch research for multiple companies."
                if master_only_label
                else "No second covered company could be identified in your comparison question."
            ),
        }

    target_period = auth_ctx["analysis_period"]
    comp_a = _summarize_stored_company_for_comparison(db, user.id, primary_stock, target_period)
    comp_b = _summarize_stored_company_for_comparison(db, user.id, sec_stock, target_period)

    disclosures: List[str] = []
    if comp_a.get("sector") != comp_b.get("sector"):
        disclosures.append(
            f"Cross-sector comparison: {comp_a['ticker']} operates in '{comp_a.get('sector') or 'Unknown'}' whereas {comp_b['ticker']} operates in '{comp_b.get('sector') or 'Unknown'}'; margin and leverage norms differ across sectors."
        )
    if not comp_a.get("has_persisted_workflow") or not comp_b.get("has_persisted_workflow"):
        missing = [c["ticker"] for c in (comp_a, comp_b) if not c.get("has_persisted_workflow")]
        disclosures.append(
            f"Missing complete stored research report for: {', '.join(missing)}. Only available stored metrics/prices are shown."
        )
    elif comp_a.get("analysis_period") != comp_b.get("analysis_period"):
        disclosures.append(
            f"Period difference: {comp_a['ticker']} report covers {comp_a.get('analysis_period')}, whereas {comp_b['ticker']} covers {comp_b.get('analysis_period')}."
        )

    return {
        "tool": "compare_stored_company_research",
        "status": "OK",
        "primary": comp_a,
        "secondary": comp_b,
        "compatibility_disclosures": disclosures,
    }


def get_recent_company_news(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
    allow_external_refresh: bool = False,
) -> Dict[str, Any]:
    stock: Optional[models.Stock] = auth_ctx.get("_stock_row")
    if not stock:
        return {"tool": "get_recent_company_news", "status": "NO_COMPANY", "items": []}

    now_utc = datetime.datetime.now(datetime.timezone.utc)
    latest_stored = (
        db.query(models.FinancialNews)
        .filter(models.FinancialNews.stock_id == stock.id)
        .order_by(desc(models.FinancialNews.published_at), desc(models.FinancialNews.id))
        .limit(8)
        .all()
    )

    is_stale = True
    if latest_stored and latest_stored[0].retrieved_at:
        ret = latest_stored[0].retrieved_at
        if ret.tzinfo is None:
            ret = ret.replace(tzinfo=datetime.timezone.utc)
        age_mins = (now_utc - ret).total_seconds() / 60.0
        is_stale = age_mins > settings.NEWS_CACHE_EXPIRY_MINUTES

    external_status = "NOT_ATTEMPTED_FRESH_CACHE"
    external_error: Optional[str] = None
    newly_ingested = 0
    duplicates_skipped = 0
    sources_used: List[str] = []

    if (allow_external_refresh or is_stale or len(latest_stored) == 0) and not settings.TESTING:
        try:
            with data_service._get_stock_lock(stock.id):
                collect_res = news_collector.collect_and_store(db, stock)
            newly_ingested = int(collect_res.get("records_ingested") or 0)
            duplicates_skipped = int(collect_res.get("records_skipped") or 0)
            sources_used = list(collect_res.get("sources_used") or [])
            external_status = collect_res.get("status", "SUCCESS")
            if collect_res.get("error"):
                external_error = str(collect_res.get("error"))
        except Exception as exc:
            external_status = "FAILED"
            external_error = f"External news retrieval failed: {type(exc).__name__}"
            logger.warning(f"Copilot bounded news refresh failed for stock_id={stock.id}: {external_error}")
    elif settings.TESTING and (allow_external_refresh or is_stale):
        external_status = "SERVED_FROM_ISOLATED_STORE"

    refreshed_rows = (
        db.query(models.FinancialNews)
        .filter(models.FinancialNews.stock_id == stock.id)
        .order_by(desc(models.FinancialNews.published_at), desc(models.FinancialNews.id))
        .limit(6)
        .all()
    )

    return {
        "tool": "get_recent_company_news",
        "source_mode": "CURRENT_NEWS_STORE_DISTINCT_FROM_HISTORICAL_REPORT",
        "historical_report_distinction": (
            f"Note: Active page shows historical snapshot {auth_ctx.get('workflow_id') or auth_ctx.get('result_id')}; items below reflect current stored/retrieved news separately."
            if auth_ctx.get("is_historical")
            else "Current stored news collection."
        ),
        "external_retrieval_status": external_status,
        "external_error": external_error,
        "newly_ingested_count": newly_ingested,
        "duplicates_skipped_count": duplicates_skipped,
        "sources_used": sources_used,
        "items": [
            {
                "id": n.id,
                "headline": sanitize_untrusted_text(n.headline, max_len=200),
                "excerpt": sanitize_untrusted_text(n.excerpt, max_len=220) if n.excerpt else None,
                "publisher": n.publisher,
                "source_type": n.source_type,
                "published_at": n.published_at.isoformat() if n.published_at else None,
                "retrieved_at": n.retrieved_at.isoformat() if n.retrieved_at else None,
                "url": n.url if n.url and (n.url.startswith("https://") or n.url.startswith("http://")) else None,
            }
            for n in refreshed_rows
        ],
    }


def get_financial_definition(term: Optional[str]) -> Dict[str, Any]:
    key = (term or "").strip().lower()
    entry = _GLOSSARY.get(key)
    if not entry:
        for gk, gv in _GLOSSARY.items():
            if gk in key or key in gk:
                entry = gv
                break
    if not entry:
        return {
            "tool": "get_financial_definition",
            "status": "AVAILABLE_TOPICS",
            "supported_terms": sorted({v["term"] for v in _GLOSSARY.values()}),
        }
    return {"tool": "get_financial_definition", "status": "FOUND", **entry}


def get_application_help(page_id: Optional[str]) -> Dict[str, Any]:
    pid = (page_id or "overview").strip().lower()
    return {
        "tool": "get_application_help",
        "current_page": pid,
        "page_guidance": _APP_HELP.get(pid, _APP_HELP["overview"]),
        "workspace_features": _APP_HELP,
    }


def get_document_explanation_context(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Retrieves stored corporate filing metadata and ONLY substantive extracted text when available.
    Strictly prevents summarizing restricted or metadata-only filings.
    """
    doc: Optional[models.FinancialDocument] = auth_ctx.get("_document_row")
    if not doc:
        return {
            "tool": "get_document_explanation_context",
            "status": "NO_DOCUMENT",
            "substantive_content_available": False,
        }

    summary_txt = sanitize_untrusted_text(doc.extracted_summary or "", max_len=2400)
    is_substantive, quality_note = evaluate_document_substantive_extraction(doc)
    return {
        "tool": "get_document_explanation_context",
        "status": "OK",
        "document_id": doc.id,
        "title": sanitize_untrusted_text(doc.title, max_len=240),
        "document_type": doc.document_type,
        "fiscal_year": doc.fiscal_year,
        "fiscal_quarter": doc.fiscal_quarter,
        "publication_date": doc.publication_date.isoformat() if doc.publication_date else None,
        "source_name": doc.source_name,
        "extraction_status": doc.extraction_status,
        "page_count": doc.page_count,
        "source_url": doc.source_url if doc.source_url and (doc.source_url.startswith("https://") or doc.source_url.startswith("http://")) else None,
        "substantive_content_available": is_substantive,
        "extracted_summary": summary_txt if is_substantive else None,
        "disclosure": (
            "Full substantive filing excerpt extracted cleanly."
            if is_substantive
            else f"{quality_note} EquityLens cannot summarize unread or metadata-only filing content."
        ),
    }


def compare_two_historical_reports(
    db: Session,
    user: models.User,
    auth_ctx: Dict[str, Any],
) -> Dict[str, Any]:
    """Runs deterministic two-report historical delta comparison for authorized same-company workflows."""
    prev_id = auth_ctx.get("secondary_workflow_id")
    next_id = auth_ctx.get("workflow_id")
    if not prev_id or not next_id:
        return {
            "tool": "compare_two_historical_reports",
            "status": "MISSING_WORKFLOW_PAIR",
            "message": "Select two persisted comprehensive reports for this company to explain what changed.",
        }
    try:
        comp = compare_persisted_reports(
            db=db,
            user=user,
            previous_workflow_id=prev_id,
            next_workflow_id=next_id,
        )
        return {"tool": "compare_two_historical_reports", "status": "OK", **comp}
    except (WorkflowComparisonNotFoundError, UnauthorizedComparisonError, InvalidComparisonError, UnreadyComparisonReportError) as exc:
        return {
            "tool": "compare_two_historical_reports",
            "status": "UNAVAILABLE",
            "message": str(exc),
        }
