"""Deterministic company-to-company visual & financial comparison using stored validated data."""

import datetime
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import desc
from sqlalchemy.orm import Session

from backend.app.db import models
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.provider_governance import classify_source_provenance
from backend.app.services.research_persistence_service import (
    METHODOLOGY_VERSIONS,
    slice_prices_for_period,
)

SUPPORTED_COMPARISON_PERIODS: Dict[str, int] = {
    "1mo": 31,
    "3mo": 92,
    "6mo": 184,
    "1y": 380,
}


class StockComparisonNotFoundError(Exception):
    """Raised when one or both selected stocks do not exist."""


class InvalidStockComparisonError(ValueError):
    """Raised when comparing identical stocks, invalid periods, or non-equity indices."""


def _as_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, dict):
        return _as_float(val.get("value"))
    try:
        return float(str(val).strip())
    except (ValueError, TypeError):
        return None


def _compute_normalized_and_drawdown(
    prices_a: List[models.MarketPrice],
    prices_b: List[models.MarketPrice],
    prices_bench: List[models.MarketPrice],
    period: str,
) -> Dict[str, Any]:
    """
    Aligns Company A, Company B, and optional NIFTY 50 benchmark strictly on common valid trading dates,
    normalizes each compatible price series to 100 on t0, computes period cumulative returns (%),
    return difference (pp), benchmark-relative return (pp), and comparative drawdown series.
    Never mixes adjusted and unadjusted series silently.
    """
    sliced_a = slice_prices_for_period(prices_a, period)
    sliced_b = slice_prices_for_period(prices_b, period)

    map_a = {p.date: p for p in sliced_a if p.close is not None and float(p.close) > 0}
    map_b = {p.date: p for p in sliced_b if p.close is not None and float(p.close) > 0}
    common_dates = sorted(set(map_a.keys()) & set(map_b.keys()))

    if len(common_dates) < 2:
        return {
            "status": "INSUFFICIENT_COMMON_DATES",
            "period": period,
            "price_basis": None,
            "basis_disclosure": "Fewer than 2 overlapping trading dates exist between the two companies for this period.",
            "common_sessions": len(common_dates),
            "start_date": common_dates[0].isoformat() if common_dates else None,
            "end_date": common_dates[-1].isoformat() if common_dates else None,
            "series": [],
            "drawdown_series": [],
            "performance_summary": {
                "company_a_return_pct": None,
                "company_b_return_pct": None,
                "difference_pp": None,
            },
            "benchmark": {
                "available": False,
                "symbol": "NIFTY50",
                "display_name": "NIFTY 50",
                "reason": "Insufficient common equity trading dates to align benchmark comparison.",
            },
        }

    has_adj_a = all(map_a[d].adj_close is not None and float(map_a[d].adj_close) > 0 for d in common_dates)
    has_adj_b = all(map_b[d].adj_close is not None and float(map_b[d].adj_close) > 0 for d in common_dates)

    if has_adj_a and has_adj_b:
        price_basis = "ADJUSTED_CLOSE"
        basis_disclosure = (
            "Normalized series uses corporate-action-adjusted daily closing prices (Adjusted Price(t) / Adjusted Price(t0) * 100) "
            "for both companies. Reflects price series alignment rather than full dividend reinvestment guarantees."
        )
        val_a = [float(map_a[d].adj_close) for d in common_dates]
        val_b = [float(map_b[d].adj_close) for d in common_dates]
    else:
        price_basis = "RAW_CLOSE"
        basis_disclosure = (
            "Normalized series falls back cleanly to unadjusted daily EOD closing prices for BOTH companies because "
            "complete corporate-action-adjusted series were unavailable for at least one company (adjusted and unadjusted series are never mixed)."
        )
        val_a = [float(map_a[d].close) for d in common_dates]
        val_b = [float(map_b[d].close) for d in common_dates]

    base_a = val_a[0]
    base_b = val_b[0]

    # Benchmark alignment strictly on overlapping dates with common_dates
    bench_map = {
        p.date: float(p.close)
        for p in slice_prices_for_period(prices_bench, period)
        if p.close is not None and float(p.close) > 0
    }
    bench_common = [d for d in common_dates if d in bench_map]
    bench_usable = len(bench_common) >= 5

    # Section 14.3: Align Company A, Company B, and NIFTY 50 strictly onto the exact identical shared dates
    # whenever a usable benchmark is active so period returns and plotted curves cover identical sessions.
    aligned_dates = bench_common if bench_usable else common_dates
    if bench_usable:
        val_a = [float(map_a[d].adj_close if price_basis == "ADJUSTED_CLOSE" else map_a[d].close) for d in aligned_dates]
        val_b = [float(map_b[d].adj_close if price_basis == "ADJUSTED_CLOSE" else map_b[d].close) for d in aligned_dates]
        base_a = val_a[0]
        base_b = val_b[0]

    bench_base = bench_map[aligned_dates[0]] if bench_usable else None

    if price_basis == "RAW_CLOSE":
        basis_disclosure = (
            "PROVISIONAL BASIS NOTICE (UNADJUSTED CLOSE): Normalized series falls back cleanly to unadjusted daily EOD "
            "closing prices for BOTH companies because complete corporate-action-adjusted series were unavailable for at least one company. "
            "Unadjusted series can be distorted by stock splits, bonus issues, or dividends; adjusted and unadjusted prices are never mixed."
        )

    # Precompute running peak drawdowns + aligned normalized curve
    norm_series: List[Dict[str, Any]] = []
    drawdown_series: List[Dict[str, Any]] = []
    peak_a = val_a[0]
    peak_b = val_b[0]

    for idx, dt in enumerate(aligned_dates):
        pa = val_a[idx]
        pb = val_b[idx]
        if pa > peak_a:
            peak_a = pa
        if pb > peak_b:
            peak_b = pb
        na = round((pa / base_a) * 100.0, 2)
        nb = round((pb / base_b) * 100.0, 2)
        dda = round(((pa - peak_a) / peak_a) * 100.0, 2)
        ddb = round(((pb - peak_b) / peak_b) * 100.0, 2)

        row_norm: Dict[str, Any] = {
            "date": dt.isoformat(),
            "company_a_normalized": na,
            "company_b_normalized": nb,
        }
        if bench_usable and dt in bench_map and bench_base:
            row_norm["benchmark_normalized"] = round((bench_map[dt] / bench_base) * 100.0, 2)
        norm_series.append(row_norm)

        drawdown_series.append({
            "date": dt.isoformat(),
            "company_a_drawdown_pct": dda,
            "company_b_drawdown_pct": ddb,
        })

    cum_a = round(((val_a[-1] / base_a) - 1.0) * 100.0, 2)
    cum_b = round(((val_b[-1] / base_b) - 1.0) * 100.0, 2)
    diff_pp = round(cum_a - cum_b, 2)

    bench_summary: Dict[str, Any]
    if bench_usable and bench_base:
        b_start = aligned_dates[0]
        b_end = aligned_dates[-1]
        ret_bench = round(((bench_map[b_end] / bench_base) - 1.0) * 100.0, 2)
        bench_summary = {
            "available": True,
            "symbol": "NIFTY50",
            "display_name": "NIFTY 50",
            "common_sessions": len(aligned_dates),
            "start_date": b_start.isoformat(),
            "end_date": b_end.isoformat(),
            "benchmark_return_pct": ret_bench,
            "company_a_period_return_pct": cum_a,
            "company_b_period_return_pct": cum_b,
            "company_a_relative_pp": round(cum_a - ret_bench, 2),
            "company_b_relative_pp": round(cum_b - ret_bench, 2),
            "basis_disclosure": (
                f"Simple period return difference in percentage points (Company {price_basis} return minus NIFTY 50 price-index return) "
                f"aligned across identical {len(aligned_dates)} common sessions ({b_start.isoformat()} to {b_end.isoformat()}); not Jensen's alpha or dividend-reinvested total return."
            ),
        }
    else:
        bench_summary = {
            "available": False,
            "symbol": "NIFTY50",
            "display_name": "NIFTY 50",
            "common_sessions": len(bench_common),
            "reason": "Compatible NIFTY 50 historical observations over the aligned period are insufficient (< 5 common sessions).",
        }

    return {
        "status": "AVAILABLE",
        "period": period,
        "price_basis": price_basis,
        "raw_close_caution": price_basis == "RAW_CLOSE",
        "basis_disclosure": basis_disclosure,
        "common_sessions": len(aligned_dates),
        "start_date": aligned_dates[0].isoformat(),
        "end_date": aligned_dates[-1].isoformat(),
        "series": norm_series,
        "drawdown_series": drawdown_series,
        "performance_summary": {
            "company_a_return_pct": cum_a,
            "company_b_return_pct": cum_b,
            "difference_pp": diff_pp,
        },
        "benchmark": bench_summary,
    }


def _latest_authorized_workflow_id(db: Session, user_id: int, stock_id: int) -> Optional[str]:
    wf = (
        db.query(models.WorkflowExecution.workflow_id)
        .filter(
            models.WorkflowExecution.user_id == user_id,
            models.WorkflowExecution.stock_id == stock_id,
            models.WorkflowExecution.is_report_persisted.is_(True),
        )
        .order_by(desc(models.WorkflowExecution.created_at), desc(models.WorkflowExecution.id))
        .first()
    )
    return wf[0] if wf else None


def _extract_ratio_val(ratios: Dict[str, Any], key: str) -> Tuple[Optional[float], str, bool, Optional[str]]:
    raw = ratios.get(key)
    if not isinstance(raw, dict):
        num = _as_float(raw)
        return num, ("Not Available" if num is None else f"{num}"), False, None
    val = _as_float(raw.get("value"))
    fmt = raw.get("formatted") or ("Not Available" if val is None else f"{val}")
    prov = bool(raw.get("is_provisional") or raw.get("uses_older_bvps_fallback"))
    reason = raw.get("unavailable_reason")
    return val, str(fmt), prov, reason


def build_company_comparison(
    db: Session,
    user_id: int,
    stock_a_id: int,
    stock_b_id: int,
    period: str = "1y",
    include_benchmark: bool = True,
) -> Dict[str, Any]:
    """
    Compares two distinct EQUITY companies deterministically using stored PostgreSQL market prices,
    financial metrics, and deterministic risk/fundamental/news calculations.
    Zero Gemini calls, zero automatic specialist agent persistence side effects.
    """
    period_norm = (period or "1y").strip().lower()
    if period_norm not in SUPPORTED_COMPARISON_PERIODS:
        raise InvalidStockComparisonError(
            f"Unsupported comparison period '{period}'. Allowed: {', '.join(SUPPORTED_COMPARISON_PERIODS.keys())}."
        )
    if stock_a_id == stock_b_id:
        raise InvalidStockComparisonError("Select two different companies to compare.")

    st_a = db.query(models.Stock).filter(models.Stock.id == stock_a_id).first()
    if not st_a:
        raise StockComparisonNotFoundError(f"Company A (stock_id={stock_a_id}) was not found.")
    st_b = db.query(models.Stock).filter(models.Stock.id == stock_b_id).first()
    if not st_b:
        raise StockComparisonNotFoundError(f"Company B (stock_id={stock_b_id}) was not found.")

    if getattr(st_a, "instrument_type", "EQUITY") != "EQUITY" or getattr(st_b, "instrument_type", "EQUITY") != "EQUITY":
        raise InvalidStockComparisonError("Stock comparison is strictly for listed equity companies, not market indices.")

    # Load MarketPrice rows cleanly
    prices_a = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == st_a.id)
        .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
        .all()
    )
    prices_b = (
        db.query(models.MarketPrice)
        .filter(models.MarketPrice.stock_id == st_b.id)
        .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
        .all()
    )
    prices_bench: List[models.MarketPrice] = []
    if include_benchmark:
        nifty_row = (
            db.query(models.Stock)
            .filter(models.Stock.ticker == "NIFTY50", models.Stock.instrument_type == "INDEX")
            .first()
        )
        if nifty_row:
            prices_bench = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == nifty_row.id)
                .order_by(models.MarketPrice.date.asc(), models.MarketPrice.id.asc())
                .all()
            )

    price_perf = _compute_normalized_and_drawdown(prices_a, prices_b, prices_bench, period_norm)

    # Pure deterministic snapshots (zero LLM calls, zero writes)
    fund_a = fundamental_agent.compute_deterministic_snapshot(db, st_a.id)
    fund_b = fundamental_agent.compute_deterministic_snapshot(db, st_b.id)
    tech_a = technical_agent.compute_deterministic_snapshot(db, st_a.id, analysis_period=period_norm)
    tech_b = technical_agent.compute_deterministic_snapshot(db, st_b.id, analysis_period=period_norm)
    news_a = news_sentiment_agent.compute_deterministic_snapshot(db, st_a.id)
    news_b = news_sentiment_agent.compute_deterministic_snapshot(db, st_b.id)
    risk_a = risk_agent.compute_deterministic_snapshot(db, st_a.id, analysis_period=period_norm)
    risk_b = risk_agent.compute_deterministic_snapshot(db, st_b.id, analysis_period=period_norm)

    # Latest authorized workflow IDs owned by caller (if any)
    wf_a_id = _latest_authorized_workflow_id(db, user_id, st_a.id)
    wf_b_id = _latest_authorized_workflow_id(db, user_id, st_b.id)

    # Compatibility assessment before metric comparison (Section 14.5: reporting period, methodology, scope, currency/units, basis, provisional)
    cd_a = fund_a.get("calculation_details") or {}
    cd_b = fund_b.get("calculation_details") or {}
    scope_a = str(cd_a.get("reporting_basis") or "consolidated").upper()
    scope_b = str(cd_b.get("reporting_basis") or "consolidated").upper()
    curr_a = str(cd_a.get("currency") or st_a.currency or "INR").upper()
    curr_b = str(cd_b.get("currency") or st_b.currency or "INR").upper()
    unit_a = str(cd_a.get("monetary_unit") or "standard").lower()
    unit_b = str(cd_b.get("monetary_unit") or "standard").lower()
    rep_a = fund_a.get("reporting_period") or "N/A"
    rep_b = fund_b.get("reporting_period") or "N/A"
    meth_a = str(fund_a.get("methodology_version") or METHODOLOGY_VERSIONS.get("FUNDAMENTAL", ""))
    meth_b = str(fund_b.get("methodology_version") or METHODOLOGY_VERSIONS.get("FUNDAMENTAL", ""))
    cross_sector = (st_a.sector or "").strip().lower() != (st_b.sector or "").strip().lower()

    disclosures: List[Dict[str, str]] = []
    block_financial = False
    block_financial_reason: Optional[str] = None

    if price_perf.get("raw_close_caution"):
        disclosures.append({
            "code": "PROVISIONAL_RAW_CLOSE_FALLBACK",
            "severity": "WARNING",
            "message": (
                "Market return alignment uses unadjusted RAW_CLOSE prices because complete adjusted close data was unavailable "
                "for at least one company; corporate actions (splits/bonuses/dividends) may affect raw returns."
            ),
        })

    if curr_a != curr_b:
        block_financial = True
        block_financial_reason = f"Currency mismatch ({curr_a} vs {curr_b}); cross-currency financial comparison is blocked."
        disclosures.append({"code": "CURRENCY_MISMATCH", "severity": "WARNING", "message": block_financial_reason})
    if scope_a != scope_b:
        block_financial = True
        block_financial_reason = f"Accounting scope mismatch ({scope_a} vs {scope_b}); consolidated and standalone ratios are not comparable."
        disclosures.append({"code": "ACCOUNTING_SCOPE_MISMATCH", "severity": "WARNING", "message": block_financial_reason})
    if unit_a != unit_b:
        block_financial = True
        block_financial_reason = f"Monetary unit mismatch ({unit_a} vs {unit_b})."
        disclosures.append({"code": "UNIT_MISMATCH", "severity": "WARNING", "message": block_financial_reason})
    if meth_a and meth_b and meth_a != meth_b:
        block_financial = True
        block_financial_reason = f"Methodology mismatch ({meth_a} vs {meth_b})."
        disclosures.append({"code": "METHODOLOGY_MISMATCH", "severity": "WARNING", "message": block_financial_reason})

    if cross_sector:
        disclosures.append({
            "code": "CROSS_SECTOR_COMPARISON",
            "severity": "INFO",
            "message": (
                f"Cross-sector comparison: {st_a.ticker} ({st_a.sector or 'Unknown'}) vs {st_b.ticker} ({st_b.sector or 'Unknown'}). "
                "Differences in business models, asset intensity, capital structure, and regulatory regimes affect ratio interpretation."
            ),
        })
    if rep_a != rep_b:
        disclosures.append({
            "code": "REPORTING_PERIOD_OFFSET",
            "severity": "INFO",
            "message": f"Financial reporting periods differ ({st_a.ticker}: {rep_a} vs {st_b.ticker}: {rep_b}).",
        })

    cmp_sources = [getattr(p, "source", None) for p in [*prices_a[-5:], *prices_b[-5:], *prices_bench[-5:]]]
    cmp_prov = classify_source_provenance(cmp_sources)
    if cmp_prov["is_synthetic_demo"]:
        disclosures.append({
            "code": "SYNTHETIC_DEMO_DATA",
            "severity": "WARNING",
            "message": (
                "Synthetic Demonstration Data: Compared equity and benchmark series incorporate clearly labelled "
                "synthetic demonstration fixtures (synthetic_demo_fixture) with external provider feeds disabled; illustrative only."
            ),
        })

    compatibility_matrix = {
        "analysis_horizon": period_norm,
        "reporting_periods_match": rep_a == rep_b,
        "reporting_period_a": rep_a,
        "reporting_period_b": rep_b,
        "methodology_match": meth_a == meth_b,
        "accounting_scope_match": scope_a == scope_b,
        "currency_match": curr_a == curr_b,
        "unit_match": unit_a == unit_b,
        "price_basis": price_perf.get("price_basis"),
        "raw_close_provisional": bool(price_perf.get("raw_close_caution")),
        "financial_comparison_blocked": block_financial,
    }

    ratios_a = fund_a.get("computed_ratios") or {}
    ratios_b = fund_b.get("computed_ratios") or {}
    quant_risk_a = risk_a.get("quantitative_risk") or {}
    quant_risk_b = risk_b.get("quantitative_risk") or {}
    rr_a = risk_a.get("risk_report") or {}
    rr_b = risk_b.get("risk_report") or {}
    sent_a = (news_a.get("sentiment_analysis") or {})
    sent_b = (news_b.get("sentiment_analysis") or {})

    metric_specs = [
        # Profitability (%)
        ("PROFITABILITY", "PERCENT", "operating_margin", "Operating Margin (%)", lambda: _extract_ratio_val(ratios_a, "operating_margin"), lambda: _extract_ratio_val(ratios_b, "operating_margin")),
        ("PROFITABILITY", "PERCENT", "net_profit_margin", "Net Profit Margin (%)", lambda: _extract_ratio_val(ratios_a, "net_margin"), lambda: _extract_ratio_val(ratios_b, "net_margin")),
        ("PROFITABILITY", "PERCENT", "gross_profit_margin", "Gross Margin (%)", lambda: _extract_ratio_val(ratios_a, "gross_margin"), lambda: _extract_ratio_val(ratios_b, "gross_margin")),
        ("PROFITABILITY", "PERCENT", "roe", "Return on Equity — ROE (%)", lambda: _extract_ratio_val(ratios_a, "roe"), lambda: _extract_ratio_val(ratios_b, "roe")),
        ("PROFITABILITY", "PERCENT", "roa", "Return on Assets — ROA (%)", lambda: _extract_ratio_val(ratios_a, "roa"), lambda: _extract_ratio_val(ratios_b, "roa")),
        # Growth (%)
        ("GROWTH", "PERCENT", "revenue_growth", "Revenue Growth YoY (%)", lambda: _extract_ratio_val(ratios_a, "revenue_growth_yoy"), lambda: _extract_ratio_val(ratios_b, "revenue_growth_yoy")),
        ("GROWTH", "PERCENT", "net_income_growth", "Net Income Growth YoY (%)", lambda: _extract_ratio_val(ratios_a, "net_income_growth_yoy"), lambda: _extract_ratio_val(ratios_b, "net_income_growth_yoy")),
        # Stability (Ratio x)
        ("STABILITY", "RATIO", "debt_to_equity", "Debt-to-Equity (x)", lambda: _extract_ratio_val(ratios_a, "debt_to_equity"), lambda: _extract_ratio_val(ratios_b, "debt_to_equity")),
        ("STABILITY", "RATIO", "current_ratio", "Current Ratio (x)", lambda: _extract_ratio_val(ratios_a, "current_ratio"), lambda: _extract_ratio_val(ratios_b, "current_ratio")),
        # Valuation (Multiple x)
        ("VALUATION", "MULTIPLE", "pe_ratio", "Price-to-Earnings — P/E (x)", lambda: _extract_ratio_val(ratios_a, "pe_ratio"), lambda: _extract_ratio_val(ratios_b, "pe_ratio")),
        ("VALUATION", "MULTIPLE", "pb_ratio", "Price-to-Book — P/B (x)", lambda: _extract_ratio_val(ratios_a, "pb_ratio"), lambda: _extract_ratio_val(ratios_b, "pb_ratio")),
        # Market & Risk (mixed sub-units tagged strictly)
        ("MARKET_RISK", "PERCENT", "annualized_volatility_pct", "Annualized Volatility (%)", lambda: (_as_float(quant_risk_a.get("annualized_volatility_pct")), f"{quant_risk_a.get('annualized_volatility_pct')}%" if quant_risk_a.get("annualized_volatility_pct") is not None else "Not Available", False, None), lambda: (_as_float(quant_risk_b.get("annualized_volatility_pct")), f"{quant_risk_b.get('annualized_volatility_pct')}%" if quant_risk_b.get("annualized_volatility_pct") is not None else "Not Available", False, None)),
        ("MARKET_RISK", "PERCENT", "max_drawdown_pct", "Maximum Drawdown (%)", lambda: (-abs(_as_float(quant_risk_a.get("max_drawdown_pct"))), f"-{abs(_as_float(quant_risk_a.get('max_drawdown_pct')))}%" if quant_risk_a.get("max_drawdown_pct") is not None else "Not Available", False, None) if _as_float(quant_risk_a.get("max_drawdown_pct")) is not None else (None, "Not Available", False, None), lambda: (-abs(_as_float(quant_risk_b.get("max_drawdown_pct"))), f"-{abs(_as_float(quant_risk_b.get('max_drawdown_pct')))}%" if quant_risk_b.get("max_drawdown_pct") is not None else "Not Available", False, None) if _as_float(quant_risk_b.get("max_drawdown_pct")) is not None else (None, "Not Available", False, None)),
        ("MARKET_RISK", "PERCENT", "var_95_daily_pct", "Daily 95% Historical VaR (%)", lambda: (-abs(_as_float(quant_risk_a.get("var_95_daily_pct"))), f"-{abs(_as_float(quant_risk_a.get('var_95_daily_pct')))}%" if quant_risk_a.get("var_95_daily_pct") is not None else "Not Available", False, None) if _as_float(quant_risk_a.get("var_95_daily_pct")) is not None else (None, "Not Available", False, None), lambda: (-abs(_as_float(quant_risk_b.get("var_95_daily_pct"))), f"-{abs(_as_float(quant_risk_b.get('var_95_daily_pct')))}%" if quant_risk_b.get("var_95_daily_pct") is not None else "Not Available", False, None) if _as_float(quant_risk_b.get("var_95_daily_pct")) is not None else (None, "Not Available", False, None)),
        ("MARKET_RISK", "SCORE_100", "risk_score", "Composite Risk Score (0–100)", lambda: (_as_float(rr_a.get("risk_score")), f"{rr_a.get('risk_score')}/100 ({rr_a.get('risk_level')})" if rr_a.get("risk_score") is not None else "Not Available", False, None), lambda: (_as_float(rr_b.get("risk_score")), f"{rr_b.get('risk_score')}/100 ({rr_b.get('risk_level')})" if rr_b.get("risk_score") is not None else "Not Available", False, None)),
        ("MARKET_RISK", "SCORE_100", "fundamental_score", "Fundamental Score (0–100)", lambda: (_as_float((fund_a.get("interpretation") or {}).get("assessment_score_100")), f"{(fund_a.get('interpretation') or {}).get('assessment_score_100')}/100 ({(fund_a.get('interpretation') or {}).get('overall_fundamental_verdict')})" if (fund_a.get("interpretation") or {}).get("assessment_score_100") is not None else "Not Available", False, None), lambda: (_as_float((fund_b.get("interpretation") or {}).get("assessment_score_100")), f"{(fund_b.get('interpretation') or {}).get('assessment_score_100')}/100 ({(fund_b.get('interpretation') or {}).get('overall_fundamental_verdict')})" if (fund_b.get("interpretation") or {}).get("assessment_score_100") is not None else "Not Available", False, None)),
        ("MARKET_RISK", "SIGNED_SCORE", "sentiment_score", "News Sentiment Score (-1 to +1)", lambda: (_as_float(sent_a.get("sentiment_score")), f"{sent_a.get('sentiment_score')} ({sent_a.get('overall_sentiment')})" if sent_a.get("sentiment_score") is not None else "Not Available", False, None), lambda: (_as_float(sent_b.get("sentiment_score")), f"{sent_b.get('sentiment_score')} ({sent_b.get('overall_sentiment')})" if sent_b.get("sentiment_score") is not None else "Not Available", False, None)),
    ]

    financial_rows: List[Dict[str, Any]] = []
    for cat, unit_group, mkey, mlabel, fn_a, fn_b in metric_specs:
        va, fa_str, prov_a, rsn_a = fn_a()
        vb, fb_str, prov_b, rsn_b = fn_b()

        is_fin_blocked = block_financial and cat in ("PROFITABILITY", "GROWTH", "STABILITY", "VALUATION")
        if is_fin_blocked:
            comparable = False
            status_lbl = "INCOMPATIBLE_BLOCKED"
            note = block_financial_reason
        elif va is None or vb is None:
            comparable = False
            status_lbl = "MISSING_ONE_OR_BOTH"
            reasons = [r for r in (rsn_a, rsn_b) if r]
            note = "; ".join(reasons) if reasons else "Metric unavailable for at least one company."
        else:
            comparable = True
            status_lbl = "COMPARABLE_WITH_CAVEATS" if (prov_a or prov_b or cross_sector) else "COMPARABLE"
            note = (
                "Provisional or period-fallback metric included on one side."
                if (prov_a or prov_b)
                else None
            )

        financial_rows.append({
            "category": cat,
            "unit_group": unit_group,
            "metric_key": mkey,
            "label": mlabel,
            "company_a_value": va,
            "company_a_formatted": fa_str,
            "company_a_provisional": prov_a,
            "company_b_value": vb,
            "company_b_formatted": fb_str,
            "company_b_provisional": prov_b,
            "comparable": comparable,
            "status": status_lbl,
            "note": note,
        })

    sum_a = market_data_collector.compute_summary(db, st_a.id)
    sum_b = market_data_collector.compute_summary(db, st_b.id)

    def _company_profile(st: models.Stock, sum_m: Dict[str, Any], fund_s: Dict[str, Any], tech_s: Dict[str, Any], news_s: Dict[str, Any], risk_s: Dict[str, Any], wf_id: Optional[str]) -> Dict[str, Any]:
        rep_p = fund_s.get("reporting_period") or "N/A"
        f_verdict = (fund_s.get("interpretation") or {}).get("overall_fundamental_verdict") or "UNAVAILABLE"
        t_bias = (tech_s.get("interpretation") or {}).get("overall_technical_bias") or "UNAVAILABLE"
        s_lbl = (news_s.get("sentiment_analysis") or {}).get("overall_sentiment") or "NEUTRAL"
        r_lvl = (risk_s.get("risk_report") or {}).get("risk_level") or "UNAVAILABLE"
        r_score = (risk_s.get("risk_report") or {}).get("risk_score")
        has_fin = (fund_s.get("metrics_available") or 0) > 0
        has_px = (sum_m.get("data_points_count") or 0) > 0
        return {
            "stock_id": st.id,
            "ticker": st.ticker,
            "company_name": st.name,
            "exchange": st.exchange,
            "sector": st.sector or "Equities",
            "industry": st.industry,
            "currency": st.currency or "INR",
            "latest_price": sum_m.get("latest_price"),
            "latest_trading_date": str(sum_m.get("latest_trading_date")) if sum_m.get("latest_trading_date") else None,
            "price_sessions_count": int(sum_m.get("data_points_count") or 0),
            "financial_metrics_count": int(fund_s.get("metrics_available") or 0),
            "reporting_period": rep_p,
            "methodology_versions": METHODOLOGY_VERSIONS,
            "authorized_workflow_id": wf_id,
            "classifications": {
                "FUNDAMENTAL": f_verdict,
                "TECHNICAL": t_bias,
                "NEWS_SENTIMENT": s_lbl,
                "RISK": f"{r_lvl} ({r_score}/100)" if r_score is not None else r_lvl,
            },
            "has_sufficient_stored_data": has_fin or has_px,
            "missing_research_notice": (
                None
                if (wf_id and has_fin)
                else "No persisted comprehensive report or partial stored financial coverage for this account — use Run Research to generate full specialist insights."
            ),
        }

    return {
        "comparison_type": "STOCK_TO_STOCK_DETERMINISTIC",
        "period": period_norm,
        "company_a": _company_profile(st_a, sum_a, fund_a, tech_a, news_a, risk_a, wf_a_id),
        "company_b": _company_profile(st_b, sum_b, fund_b, tech_b, news_b, risk_b, wf_b_id),
        "compatibility_disclosures": disclosures,
        "compatibility_matrix": compatibility_matrix,
        "price_performance": price_perf,
        "risk_contributors": {
            "company_a": (risk_a.get("quantitative_risk") or {}).get("risk_contributors") or rr_a.get("risk_contributors") or [],
            "company_b": (risk_b.get("quantitative_risk") or {}).get("risk_contributors") or rr_b.get("risk_contributors") or [],
            "disclosure": (
                "Risk scores and VaR reflect historical price volatility and balance-sheet leverage; they are descriptive risk indicators and do not guarantee future downside outcomes."
            ),
        },
        "financial_metrics": financial_rows,
        "advisory_disclaimer": (
            "Objective multi-dimensional financial comparison only. EquityLens does not rank companies as superior investments or issue BUY, SELL, or HOLD recommendations."
        ),
    }
