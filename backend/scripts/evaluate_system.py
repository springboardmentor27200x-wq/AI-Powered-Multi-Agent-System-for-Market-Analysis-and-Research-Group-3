"""Reproducible evaluation benchmark runner for StockSage."""

import json
import math
import sys
import time
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.agents.fundamental_agent import FundamentalAgentOutput
from app.agents.news_agent import NewsAgentOutput
from app.agents.risk_agent import RiskAgentOutput
from app.agents.supervisor import execute_research_workflow
from app.agents.technical_agent import TechnicalAgentOutput
from app.services.fundamental_analysis import compute_fundamentals_from_inputs
from app.services.risk_analysis import assess_risk_metrics
from app.services.technical_analysis import calculate_ema, calculate_rsi, calculate_sma
from app.services.telemetry import compute_report_completeness, estimate_cost_usd


def check_calculation_accuracy() -> dict:
    """Validates Python technical, risk, and fundamental formulas against independent baselines."""
    series = pd.Series([100.0 + i * 1.2 + math.sin(i) * 2.0 for i in range(60)])
    sma_app = float(calculate_sma(series, 20).iloc[-1])
    sma_ref = float(np.mean(series.iloc[-20:]))

    ema_app = float(calculate_ema(series, 20).iloc[-1])
    ema_ref = float(series.ewm(span=20, adjust=False).mean().iloc[-1])

    mono_up = pd.Series(np.linspace(100.0, 150.0, 30))
    rsi_up = float(calculate_rsi(mono_up, 14).iloc[-1])

    df_risk = pd.DataFrame({"Close": [100.0, 120.0, 90.0, 108.0]})
    risk_out = assess_risk_metrics(df_risk, symbol="TEST.NS")
    dd_app = risk_out["metrics"]["max_drawdown_pct"]
    dd_ref = round(((90.0 - 120.0) / 120.0) * 100.0, 2)  # -25.0%

    fund_out = compute_fundamentals_from_inputs(
        symbol="TEST.NS",
        price=1500.0,
        eps=50.0,
        book_value_per_share=300.0,
        revenue_current=1100.0,
        revenue_previous=1000.0,
        net_income_current=220.0,
        net_income_previous=200.0,
        operating_income=275.0,
        total_debt=100.0,
        shareholders_equity=1000.0,
        current_assets=500.0,
        current_liabilities=250.0,
    )
    checks = {
        "sma20_match": abs(sma_app - sma_ref) < 1e-6,
        "ema20_match": abs(ema_app - ema_ref) < 1e-6,
        "rsi_monotone_up_100": abs(rsi_up - 100.0) < 1e-6,
        "max_drawdown_match": abs(dd_app - dd_ref) < 1e-6,
        "pe_ratio_match": fund_out["valuation"]["pe_ratio"] == 30.0,
        "pb_ratio_match": fund_out["valuation"]["pb_ratio"] == 5.0,
        "roe_pct_match": fund_out["profitability"]["roe_pct"] == 22.0,
        "current_ratio_match": fund_out["financial_stability"]["current_ratio"] == 2.0,
    }
    passed = sum(1 for ok in checks.values() if ok)
    return {
        "passed": passed,
        "total": len(checks),
        "accuracy_pct": round((passed / len(checks)) * 100.0, 1),
        "checks": checks,
    }


def check_error_recovery() -> dict:
    """Tests supervisor bounded retry recovery on an injected transient agent failure."""
    dates = pd.date_range("2026-01-01", periods=90, freq="B")
    close = np.linspace(1200.0, 1350.0, 90)
    mock_df = pd.DataFrame(
        {"Open": close - 4, "High": close + 8, "Low": close - 8, "Close": close, "Volume": np.full(90, 1_000_000)},
        index=dates,
    )
    class _StubTicker:
        info = {"currentPrice": 1350.0, "trailingPE": 20.0}
        fast_info = {"lastPrice": 1350.0, "marketCap": 1e12}
        income_stmt = pd.DataFrame()
        balance_sheet = pd.DataFrame()
        def history(self, **_kwargs):
            return mock_df

    fail_fund = FundamentalAgentOutput(status="failed", summary="", valuation_assessment="fair", financial_health="moderate", report_markdown="", execution_time_ms=5)
    ok_fund = FundamentalAgentOutput(status="success", summary="Recovered.", valuation_assessment="fair", financial_health="strong", report_markdown="### Snapshot\n- Recovered cleanly.", execution_time_ms=10)
    ok_tech = TechnicalAgentOutput(status="success", summary="Up.", trend_direction="upward", momentum_signal="bullish", report_markdown="### Trend Summary\n- Bullish.", execution_time_ms=10)
    ok_news = NewsAgentOutput(status="unavailable", overall_sentiment="neutral", summary="None.", report_markdown="### Sentiment Overview\n- None.", execution_time_ms=5)
    ok_risk = RiskAgentOutput(status="success", risk_level="LOW", summary="Low.", report_markdown="### Risk Profile\n- Low.", execution_time_ms=10)

    with (
        patch("app.agents.supervisor.yf.Ticker", return_value=_StubTicker()),
        patch("app.services.fundamental_analysis.yf.Ticker", return_value=_StubTicker()),
        patch("app.agents.supervisor.fetch_stock_news", return_value=[]),
        patch("app.agents.supervisor.settings.gemini_api_key", "eval-key"),
        patch("app.agents.report_agent.call_llm_structured", return_value=(None, "offline", 5)),
        patch("app.agents.supervisor.run_fundamental_agent", side_effect=[fail_fund, ok_fund]),
        patch("app.agents.supervisor.run_technical_agent", return_value=ok_tech),
        patch("app.agents.supervisor.run_news_agent", return_value=ok_news),
        patch("app.agents.supervisor.run_risk_agent", return_value=ok_risk),
    ):
        state = execute_research_workflow("INFY", period="3mo")

    return {
        "recovered": state["agent_outputs"]["fundamental"]["status"] == "success",
        "retries_used": state["retries"]["fundamental"],
        "report_generated": bool(state["report"].get("report_markdown")),
    }


def benchmark_live_stocks(symbols: list[str], period: str = "3mo") -> list[dict]:
    results = []
    for sym in symbols:
        t0 = time.perf_counter()
        state = execute_research_workflow(sym, period=period)
        elapsed_ms = int((time.perf_counter() - t0) * 1000)

        sources = state.get("source_documents") or []
        valid_urls = [s for s in sources if str(s.get("source_url", "")).startswith("http") and s.get("title")]
        report_md = (state.get("report") or {}).get("report_markdown", "")
        cited_in_report = sum(1 for s in valid_urls if s["source_url"] in report_md)
        completeness = compute_report_completeness(report_md)
        usage = state.get("token_usage") or {}
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0) + int(usage.get("thought_tokens") or 0)

        agent_statuses = {k: v.get("status") for k, v in (state.get("agent_outputs") or {}).items()}
        completed = sum(1 for st in agent_statuses.values() if st in ("success", "fallback", "unavailable"))

        results.append({
            "symbol": state["resolved"]["yfinance_symbol"],
            "period": period,
            "latency_ms": elapsed_ms,
            "agent_completion_pct": round((completed / 4) * 100.0, 1),
            "agent_statuses": agent_statuses,
            "source_count": len(valid_urls),
            "citation_urls_embedded_in_report": cited_in_report,
            "report_completeness_pct": completeness["score_pct"],
            "recommendation": state["report"].get("recommendation"),
            "tokens_total": int(usage.get("total_tokens") or 0),
            "estimated_cost_usd": estimate_cost_usd(in_tok, out_tok),
        })
    return results


if __name__ == "__main__":
    calc = check_calculation_accuracy()
    recovery = check_error_recovery()
    live = benchmark_live_stocks(["INFY", "RELIANCE", "HDFCBANK"], period="3mo")
    output = {
        "calculation_accuracy": calc,
        "error_recovery": recovery,
        "live_benchmarks": live,
    }
    print(json.dumps(output, indent=2))
