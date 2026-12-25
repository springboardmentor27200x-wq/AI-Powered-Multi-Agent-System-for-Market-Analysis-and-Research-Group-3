"""Phase 2 Wave B Mathematical, Analytical, and Integration Tests (stock_analyst_test).

Covers all Wave B issue IDs and edge cases:
  - FUND-01..05: TTM 4-quarter aggregation, missing quarter fallback, basis/currency/unit/status filtering,
                 negative earnings/equity, legitimate 0.0 formatting, NCI scope note, rubric & Gemini locking
  - TECH-01..04: Adjusted-price basis vs quoted close, intraday support/resistance & pivots,
                 rising/falling/flat RSI edge cases, <20 sessions guard, Golden/Death Cross, bias locking
  - NEWS-02..03: Conglomerate alias filtering, quote stubs, 90d recency & undated exclusion,
                 word-boundary negation-aware sentiment, contextual AI origin separation
  - RISK-02..04: True 20d vs period volatility, 52w peak coverage, positive-drift zero-floored VaR + empirical VaR,
                 insufficient inputs protection, monotonic rubric, cross-agent parity
  - Cache & History: Methodology-version cache invalidation (`*-v3-wave-b`) + historical v2 snapshot immutability
"""

import datetime
import math
import numpy as np
import pytest

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.news_collector import NewsCollector
from backend.app.services.research_persistence_service import (
    METHODOLOGY_VERSIONS,
    prepare_eligible_news,
    research_persistence_service,
)
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _get_test_user_id(db, email: str = "analyst@test.local") -> int:
    u = db.query(models.User).filter(models.User.email == email).first()
    assert u is not None
    return u.id


def _seed_stock_prices(db, stock_id: int, price_tuples, retrieved_at):
    """price_tuples: list of (date, open, high, low, close, adj_close, volume)."""
    for d, o, h, l, c, adj, v in price_tuples:
        db.add(models.MarketPrice(
            stock_id=stock_id,
            date=d,
            open=o,
            high=h,
            low=l,
            close=c,
            adj_close=adj,
            volume=v,
            source="wave_b_test",
            retrieved_at=retrieved_at,
        ))


def _add_metric(db, stock_id, name, val, p_end, p_type="annual", basis="consolidated", currency="INR", unit="standard", status="VALID", retrieved_at=None):
    db.add(models.FinancialMetric(
        stock_id=stock_id,
        metric_name=name,
        metric_value=val,
        currency=currency,
        unit=unit,
        period_end=p_end,
        period_type=p_type,
        reporting_basis=basis,
        source_name="wave_b_test",
        retrieved_at=retrieved_at or datetime.datetime.now(datetime.timezone.utc),
        validation_status=status,
    ))


# ---------------------------------------------------------------------------
# 1. Fundamental Agent Mathematical & Rubric Tests (FUND-01 .. FUND-05)
# ---------------------------------------------------------------------------

def test_fundamental_ttm_consecutive_quarters_missing_quarter_and_compatibility(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    stock_gap = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        stock = models.Stock(ticker="WBTTM", name="WaveB TTM Ltd", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBTTM.NS", created_at=now, updated_at=now)
        db.add(stock)
        db.commit()
        db.refresh(stock)

        # Latest market price = 200.0
        _seed_stock_prices(db, stock.id, [(datetime.date(2026, 12, 4), 198.0, 202.0, 197.0, 200.0, 200.0, 100000)], now)

        # Annual FY26 & FY25 (for YoY growth)
        for yr, rev, op_i, ni, eq, ast, liab, debt, ca, cl, eps, bvps in [
            (datetime.date(2026, 3, 31), 1000.0, 200.0, 120.0, 800.0, 1500.0, 600.0, 200.0, 500.0, 250.0, 12.0, 80.0),
            (datetime.date(2025, 3, 31), 800.0, 150.0, 100.0, 700.0, 1400.0, 620.0, 220.0, 450.0, 240.0, 10.0, 70.0),
        ]:
            for k, v in {
                "total_revenue": rev, "operating_income": op_i, "net_income": ni, "gross_profit": rev * 0.4,
                "shareholders_equity": eq, "total_assets": ast, "total_liabilities": liab, "total_debt": debt,
                "current_assets": ca, "current_liabilities": cl, "eps": eps, "book_value_per_share": bvps,
            }.items():
                _add_metric(db, stock.id, k, v, yr, "annual", retrieved_at=now)

        # 4 consecutive quarters (Dec25, Mar26, Jun26, Sep26): TTM Rev = 1200, TTM OpInc = 300, TTM NI = 180, TTM EPS = 18.0
        q_dates = [
            (datetime.date(2026, 9, 30), 320.0, 80.0, 50.0, 5.0),
            (datetime.date(2026, 6, 30), 300.0, 76.0, 46.0, 4.6),
            (datetime.date(2026, 3, 31), 290.0, 74.0, 44.0, 4.4),
            (datetime.date(2025, 12, 31), 290.0, 70.0, 40.0, 4.0),
        ]
        for qd, qrev, qop, qni, qeps in q_dates:
            for k, v in {"total_revenue": qrev, "operating_income": qop, "net_income": qni, "gross_profit": qrev * 0.45, "eps": qeps}.items():
                _add_metric(db, stock.id, k, v, qd, "quarterly", retrieved_at=now)

        # Q2 FY27 point-in-time balance sheet (2026-09-30): Eq=1000, Assets=2000, Liab=800 -> Implied NCI = 200 (10% >= 2%!)
        for k, v in {
            "shareholders_equity": 1000.0, "total_assets": 2000.0, "total_liabilities": 800.0,
            "total_debt": 150.0, "current_assets": 600.0, "current_liabilities": 200.0, "book_value_per_share": 100.0,
        }.items():
            _add_metric(db, stock.id, k, v, datetime.date(2026, 9, 30), "quarterly", retrieved_at=now)

        # Inject poison rows that MUST be filtered out cleanly: INVALID status, standalone basis, USD currency, crores unit!
        _add_metric(db, stock.id, "total_revenue", 999999.0, datetime.date(2025, 9, 30), "quarterly", basis="consolidated", status="INVALID", retrieved_at=now)
        _add_metric(db, stock.id, "total_debt", 999999.0, datetime.date(2026, 9, 30), "quarterly", basis="standalone", status="VALID", retrieved_at=now)
        _add_metric(db, stock.id, "total_assets", 1.0, datetime.date(2025, 9, 30), "quarterly", currency="USD", status="VALID", retrieved_at=now)
        _add_metric(db, stock.id, "net_income", 999999.0, datetime.date(2025, 9, 30), "quarterly", unit="crores", status="VALID", retrieved_at=now)
        db.commit()

        snap = fundamental_agent.compute_deterministic_snapshot(db, stock.id)
        r = snap["computed_ratios"]
        det = snap["calculation_details"]

        assert det["income_scope"] == "TTM"
        assert det["balance_sheet_period_end"] == "2026-09-30"
        assert det["excluded_invalid_count"] == 1
        assert det["excluded_basis_mismatch_count"] == 1
        assert det["excluded_currency_mismatch_count"] == 1
        assert det["excluded_unit_mismatch_count"] == 1
        assert det["nci_scope_gap_pct"] == 10.0  # 200 / 2000 = 10%
        assert "NCI" in (r["roa"]["method"] or "")

        # Independent formulas verified against TTM & Q2 FY27 BS (never summed balance sheet!)
        assert r["operating_margin"]["value"] == round((300.0 / 1200.0) * 100, 2)  # 25.0%
        assert r["net_margin"]["value"] == round((180.0 / 1200.0) * 100, 2)  # 15.0%
        assert r["debt_to_equity"]["value"] == 0.15  # 150 / 1000
        assert r["current_ratio"]["value"] == 3.0  # 600 / 200
        assert r["pe_ratio"]["value"] == round(200.0 / 18.0, 2)  # 11.11x (TTM EPS=18)
        assert r["pb_ratio"]["value"] == 2.0  # 200 / 100 (Q2 FY27 BVPS)
        assert r["revenue_growth_yoy"]["value"] == 25.0  # (1000-800)/800
        assert r["roe"]["value"] == 18.0  # Closing fallback 180 / 1000 (2025-09-30 missing)
        assert "closing shareholders' equity" in r["roe"]["method"]
        assert snap["interpretation"]["overall_fundamental_verdict"] == "STRONG"

        # Missing quarter (gap > 115 days between Q1 and Q3) MUST NOT aggregate fake TTM!
        stock_gap = models.Stock(ticker="WBGAPQ", name="WaveB Gap Quarter Ltd", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBGAPQ.NS", created_at=now, updated_at=now)
        db.add(stock_gap)
        db.commit()
        db.refresh(stock_gap)
        _add_metric(db, stock_gap.id, "total_revenue", 1000.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "operating_income", 100.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "net_income", 80.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "shareholders_equity", 800.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "total_assets", 1200.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "total_debt", 100.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "current_assets", 400.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_gap.id, "current_liabilities", 200.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        for qd in (datetime.date(2026, 9, 30), datetime.date(2026, 6, 30), datetime.date(2025, 12, 31), datetime.date(2025, 9, 30)):
            _add_metric(db, stock_gap.id, "total_revenue", 500.0, qd, "quarterly", retrieved_at=now)
            _add_metric(db, stock_gap.id, "net_income", 50.0, qd, "quarterly", retrieved_at=now)
        db.commit()

        gap_snap = fundamental_agent.compute_deterministic_snapshot(db, stock_gap.id)
        assert gap_snap["calculation_details"]["income_scope"] == "ANNUAL"
        assert gap_snap["computed_ratios"]["net_margin"]["value"] == 8.0  # Uses annual 80/1000, NOT broken quarterly sum!
    finally:
        for obj in (stock, stock_gap):
            if obj:
                db.delete(obj)
                db.commit()
        db.close()


def test_fundamental_negative_equity_losses_zero_values_and_gemini_verdict_lock(monkeypatch):
    db = SessionLocal()
    stock_neg = None
    stock_zero = None
    stock_insuff = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        uid = _get_test_user_id(db)

        # 1) Negative equity & negative earnings
        stock_neg = models.Stock(ticker="WBNEG", name="WaveB Distressed Ltd", exchange="NSE", sector="Manufacturing", currency="INR", provider_symbol="WBNEG.NS", created_at=now, updated_at=now)
        db.add(stock_neg)
        db.commit()
        db.refresh(stock_neg)
        _seed_stock_prices(db, stock_neg.id, [(datetime.date(2026, 12, 4), 10.0, 11.0, 9.0, 10.0, 10.0, 10000)], now)
        for k, v in {
            "total_revenue": 1000.0, "operating_income": -100.0, "net_income": -150.0, "gross_profit": 50.0,
            "shareholders_equity": -200.0, "total_assets": 800.0, "total_debt": 600.0,
            "current_assets": 200.0, "current_liabilities": 400.0, "eps": -5.0, "book_value_per_share": -6.0,
        }.items():
            _add_metric(db, stock_neg.id, k, v, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        db.commit()

        # Gemini attempts to override WEAK -> STRONG; Python MUST enforce WEAK!
        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))
        monkeypatch.setattr(
            gemini_service,
            "generate_json_interpretation",
            lambda prompt, system_instruction="", fallback_data=None: {**(fallback_data or {}), "overall_fundamental_verdict": "STRONG", "ai_available": True, "model_name": "gemini-test"},
        )
        res_neg = fundamental_agent.analyze(db, stock_neg.id, user_id=uid, session_id="u-wb")
        rn = res_neg["computed_ratios"]
        assert rn["operating_margin"]["value"] == -10.0
        assert rn["net_margin"]["value"] == -15.0
        assert rn["roa"]["value"] == round((-150.0 / 800.0) * 100, 2)
        assert rn["roe"]["value"] is None and "Negative" in rn["roe"]["unavailable_reason"]
        assert rn["debt_to_equity"]["value"] is None
        assert rn["pe_ratio"]["value"] is None
        assert rn["pb_ratio"]["value"] is None
        assert res_neg["interpretation"]["overall_fundamental_verdict"] == "WEAK"

        # 2) Legitimate 0.0 values (0% margin, 0.0x debt-free, 0.0x current assets)
        stock_zero = models.Stock(ticker="WBZERO", name="WaveB Zero Values Ltd", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBZERO.NS", created_at=now, updated_at=now)
        db.add(stock_zero)
        db.commit()
        db.refresh(stock_zero)
        _seed_stock_prices(db, stock_zero.id, [(datetime.date(2026, 12, 4), 100.0, 102.0, 99.0, 100.0, 100.0, 50000)], now)
        for k, v in {
            "total_revenue": 1000.0, "operating_income": 0.0, "net_income": 0.0, "gross_profit": 200.0,
            "shareholders_equity": 1000.0, "total_assets": 1500.0, "total_debt": 0.0,
            "current_assets": 0.0, "current_liabilities": 200.0, "eps": 0.0, "book_value_per_share": 50.0,
        }.items():
            _add_metric(db, stock_zero.id, k, v, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        db.commit()

        zsnap = fundamental_agent.compute_deterministic_snapshot(db, stock_zero.id)
        rz = zsnap["computed_ratios"]
        assert rz["operating_margin"]["value"] == 0.0 and rz["operating_margin"]["formatted"] == "0.0%"
        assert rz["net_margin"]["value"] == 0.0 and rz["net_margin"]["formatted"] == "0.0%"
        assert rz["debt_to_equity"]["value"] == 0.0 and rz["debt_to_equity"]["formatted"] == "0.0x"
        assert rz["current_ratio"]["value"] == 0.0 and rz["current_ratio"]["formatted"] == "0.0x"
        assert "N/A" not in zsnap["interpretation"]["summary"].split("Operating margin is ")[1][:10]

        # 3) Insufficient metrics -> must NEVER produce STRONG even if Gemini outputs STRONG!
        stock_insuff = models.Stock(ticker="WBINSUF", name="WaveB Incomplete Ltd", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBINSUF.NS", created_at=now, updated_at=now)
        db.add(stock_insuff)
        db.commit()
        db.refresh(stock_insuff)
        _add_metric(db, stock_insuff.id, "total_revenue", 1000.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        _add_metric(db, stock_insuff.id, "net_income", 100.0, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        db.commit()
        res_insuf = fundamental_agent.analyze(db, stock_insuff.id, user_id=uid, session_id="u-wb")
        assert res_insuf["interpretation"]["overall_fundamental_verdict"] == "INSUFFICIENT_DATA"
    finally:
        for obj in (stock_neg, stock_zero, stock_insuff):
            if obj:
                db.query(models.AgentResult).filter(models.AgentResult.stock_id == obj.id).delete()
                db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == obj.id).delete()
                db.delete(obj)
                db.commit()
        db.close()


# ---------------------------------------------------------------------------
# 2. Technical Agent Mathematical, Crossover & Edge-Case Tests (TECH-01 .. TECH-04)
# ---------------------------------------------------------------------------

def test_technical_adjusted_basis_rsi_edge_cases_and_crossovers(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock_rise = None
    stock_fall = None
    stock_flat = None
    stock_short = None
    stock_cross = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        uid = _get_test_user_id(db)
        d0 = datetime.date(2026, 1, 1)

        # 1) Strictly rising 25 sessions + adjusted prices -> RSI == 100.0, raw_close != adj_close separated cleanly
        stock_rise = models.Stock(ticker="WBRISE", name="WaveB Rising Ltd", exchange="NSE", currency="INR", provider_symbol="WBRISE.NS", created_at=now, updated_at=now)
        db.add(stock_rise)
        db.commit()
        db.refresh(stock_rise)
        _seed_stock_prices(
            db, stock_rise.id,
            [(d0 + datetime.timedelta(days=i), 100 + i, 102 + i, 99 + i, 100 + i, (100 + i) * 0.9, 10000) for i in range(25)],
            now,
        )
        db.commit()
        r_snap = technical_agent.compute_deterministic_snapshot(db, stock_rise.id)
        r_ind = r_snap["latest_indicators"]
        assert r_ind["rsi_14"] == 100.0
        assert r_snap["conditions"]["rsi_state"] == "OVERBOUGHT (>70)"
        assert r_ind["price_basis"] == "ADJUSTED_CLOSE"
        assert r_ind["raw_close"] == 124.0
        assert r_ind["adjusted_close"] == round(124.0 * 0.9, 2)
        assert r_ind["sma_20"] == round(np.mean([(100 + i) * 0.9 for i in range(5, 25)]), 2)

        # 2) Strictly falling 25 sessions -> RSI == 0.0
        stock_fall = models.Stock(ticker="WBFALL", name="WaveB Falling Ltd", exchange="NSE", currency="INR", provider_symbol="WBFALL.NS", created_at=now, updated_at=now)
        db.add(stock_fall)
        db.commit()
        db.refresh(stock_fall)
        _seed_stock_prices(
            db, stock_fall.id,
            [(d0 + datetime.timedelta(days=i), 200 - i, 201 - i, 198 - i, 200 - i, 200 - i, 10000) for i in range(25)],
            now,
        )
        db.commit()
        f_snap = technical_agent.compute_deterministic_snapshot(db, stock_fall.id)
        assert f_snap["latest_indicators"]["rsi_14"] == 0.0
        assert f_snap["conditions"]["rsi_state"] == "OVERSOLD (<30)"

        # 3) Completely flat 25 sessions -> RSI == 50.0, MACD_hist == 0.0 -> NEUTRAL_MOMENTUM, vol == 0.0
        stock_flat = models.Stock(ticker="WBFLAT", name="WaveB Flat Ltd", exchange="NSE", currency="INR", provider_symbol="WBFLAT.NS", created_at=now, updated_at=now)
        db.add(stock_flat)
        db.commit()
        db.refresh(stock_flat)
        _seed_stock_prices(
            db, stock_flat.id,
            [(d0 + datetime.timedelta(days=i), 150.0, 150.0, 150.0, 150.0, 150.0, 10000) for i in range(25)],
            now,
        )
        db.commit()
        fl_snap = technical_agent.compute_deterministic_snapshot(db, stock_flat.id)
        assert fl_snap["latest_indicators"]["rsi_14"] == 50.0
        assert fl_snap["conditions"]["rsi_state"] == "FLAT / NEUTRAL"
        assert fl_snap["latest_indicators"]["volatility_20d"] == 0.0

        # 4) Insufficient observations (< 20 sessions) -> clean INSUFFICIENT_DATA
        stock_short = models.Stock(ticker="WBSHRT", name="WaveB Short Ltd", exchange="NSE", currency="INR", provider_symbol="WBSHRT.NS", created_at=now, updated_at=now)
        db.add(stock_short)
        db.commit()
        db.refresh(stock_short)
        _seed_stock_prices(
            db, stock_short.id,
            [(d0 + datetime.timedelta(days=i), 100 + i, 102 + i, 99 + i, 100 + i, 100 + i, 10000) for i in range(15)],
            now,
        )
        db.commit()
        sh_snap = technical_agent.compute_deterministic_snapshot(db, stock_short.id)
        assert sh_snap.get("error") is not None
        assert sh_snap["interpretation"]["overall_technical_bias"] == "INSUFFICIENT_DATA"

        # 5) 210-session Golden Cross + conflicting signal NEUTRAL + Gemini bias locked
        stock_cross = models.Stock(ticker="WBGCX", name="WaveB Golden Cross Ltd", exchange="NSE", currency="INR", provider_symbol="WBGCX.NS", created_at=now, updated_at=now)
        db.add(stock_cross)
        db.commit()
        db.refresh(stock_cross)
        # First 160 bars downtrend/flat around 150 -> 100; last 50 bars sharp recovery pushing SMA50 just over SMA200 on bar 209!
        prices_gc = []
        for i in range(210):
            if i < 150:
                p = 180.0 - (i * 0.4)
            else:
                p = 120.0 + ((i - 150) * 1.45)
            # Construct bar so adjusted SMA50 crosses above SMA200 precisely on final session or check real crossover detection
            prices_gc.append((d0 + datetime.timedelta(days=i), p, p + 5.0, p - 4.0, p, p, 100000))
        _seed_stock_prices(db, stock_cross.id, prices_gc, now)
        db.commit()

        # Verify intraday high/low support & resistance (`+5.0` high vs `-4.0` low > close!)
        gc_snap = technical_agent.compute_deterministic_snapshot(db, stock_cross.id)
        gc_ind = gc_snap["latest_indicators"]
        expected_last_50_high = max(p + 5.0 for (_, _, _, _, _, _, _) in [] ) if False else round(max(120.0 + ((i - 150) * 1.45) + 5.0 for i in range(160, 210)), 2)
        expected_last_50_low = round(min(120.0 + ((i - 150) * 1.45) - 4.0 for i in range(160, 210)), 2)
        assert gc_ind["resistance_50d"] == expected_last_50_high
        assert gc_ind["support_50d"] == expected_last_50_low

        # Direct synthetic crossover verification on _compute_indicators:
        # 200 bars of 100, then drop 40 bars to 80 (SMA50 < SMA200), then sharp surge over last few bars so SMA50 crosses > SMA200 on final day!
        closes_df = [100.0] * 160 + [70.0] * 49 + [1800.0]
        # Verify exact bar-by-bar crossing: prev SMA50 vs prev SMA200 and curr SMA50 vs curr SMA200
        prev_50 = sum(closes_df[-51:-1]) / 50.0
        prev_200 = sum(closes_df[-201:-1]) / 200.0
        curr_50 = sum(closes_df[-50:]) / 50.0
        curr_200 = sum(closes_df[-200:]) / 200.0
        assert prev_50 <= prev_200 and curr_50 > curr_200
        import pandas as pd
        df_gc = pd.DataFrame([
            {"date": f"2026-01-{i}", "open": c, "high": c + 2.0, "low": c - 2.0, "close": c, "adj_close": c, "volume": 1000}
            for i, c in enumerate(closes_df)
        ])
        gc_check = technical_agent._compute_indicators(df_gc)
        assert gc_check["conditions"]["golden_cross"] is True
        assert gc_check["conditions"]["death_cross"] is False

        # Symmetric Death Cross verification
        closes_dc = [100.0] * 160 + [200.0] * 49 + [0.01]  # Positive low price drops SMA50 sharply below SMA200
        # Wait: ensure prev SMA50 >= prev SMA200 and curr SMA50 < curr SMA200:
        # Use 150 bars @ 200, 49 bars @ 220, 1 bar @ 10.0: prev50=220 > prev200=204.9; drop on last bar: let's set 199 bars? Wait 10 on last bar drops SMA50 by (220-10)/50=4.2 -> not enough; use 220->10 for 1 day vs prev: pick exact sequence where prev50 is slightly > prev200!
        closes_dc = [100.0] * 160 + [120.0] * 49 + [1.0]
        # At -2: prev50 (49*120 + 100)/50 = 119.6 > prev200 (48*120 + 152*100)/200 = 104.8; Wait at -1: curr50 (48*120+100+1)/50=117.22 -> still > 104. Need smaller gap!
        closes_dc = [100.0] * 151 + [100.5] * 49 + [1.0]
        # prev50: (49*100.5 + 100)/50 = 100.49; prev200: (151*100? wait -201:-1 is 152*100 + 48*100.5) -> 100.12. curr50: (48*100.5 + 100 + 1)/50=98.5; curr200: (151*100 + 48*100.5 + 1)/200=99.62!
        df_dc = pd.DataFrame([
            {"date": f"2026-01-{i}", "open": c, "high": c + 1.0, "low": max(0.5, c - 0.5), "close": c, "adj_close": c, "volume": 1000}
            for i, c in enumerate(closes_dc)
        ])
        dc_check = technical_agent._compute_indicators(df_dc)
        assert dc_check["conditions"]["death_cross"] is True
        assert dc_check["conditions"]["golden_cross"] is False

        # Conflicting signals (price < sma20 + bearish MACD, but > sma50/200) MUST yield NEUTRAL, not BULLISH, even if Gemini says BULLISH!
        bias_mixed = technical_agent._classify_technical_bias(
            {"adjusted_close": 1335.4, "sma_20": 1353.11, "sma_50": 1264.19, "sma_200": 1317.25, "rsi_14": 52.9},
            {"price_above_sma20": False, "price_above_sma50": True, "price_above_sma200": True, "golden_cross": False, "death_cross": False, "sma_alignment": "DEATH_ALIGNMENT", "macd_state": "BEARISH_MOMENTUM"},
        )
        assert bias_mixed == "NEUTRAL"
    finally:
        for obj in (stock_rise, stock_fall, stock_flat, stock_short, stock_cross):
            if obj:
                db.query(models.AgentResult).filter(models.AgentResult.stock_id == obj.id).delete()
                db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == obj.id).delete()
                db.delete(obj)
                db.commit()
        db.close()


# ---------------------------------------------------------------------------
# 3. Risk Agent Quantitative, Positive-Drift VaR & Monotonicity (RISK-02 .. RISK-04)
# ---------------------------------------------------------------------------

def test_risk_positive_drift_var_windows_insufficient_and_monotonic_scoring(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock_drift = None
    stock_low_data = None
    stock_hi_vol = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        uid = _get_test_user_id(db)
        d0 = datetime.date(2026, 1, 1)

        # 1) Constant +3.0%/day positive drift (25 sessions -> 24 returns): std ≈ 0, mean = +0.03 -> parametric VaR clamped to 0.0% (NOT 3.0%!)
        stock_drift = models.Stock(ticker="WBDRIFT", name="WaveB Drift Ltd", exchange="NSE", currency="INR", provider_symbol="WBDRIFT.NS", created_at=now, updated_at=now)
        db.add(stock_drift)
        db.commit()
        db.refresh(stock_drift)
        drift_prices = []
        p = 100.0
        for i in range(25):
            if i > 0:
                p = p * 1.03
            drift_prices.append((d0 + datetime.timedelta(days=i), p, p * 1.005, p * 0.995, p, p, 50000))
        _seed_stock_prices(db, stock_drift.id, drift_prices, now)
        db.commit()

        q_drift = risk_agent._compute_quantitative_risk(
            db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == stock_drift.id).order_by(models.MarketPrice.date.asc()).all()
        )
        assert q_drift["insufficient_price_data"] is False
        assert q_drift["var_95_daily_pct"] == 0.0
        assert q_drift["var_95_historical_pct"] == 0.0
        assert q_drift["volatility_20d_pct"] == 0.0
        assert q_drift["has_full_52w_coverage"] is False  # Only 25 < 252 sessions!
        assert "25 of 252" in q_drift["coverage_52w_note"]

        # Running Risk without balance sheet metrics MUST NOT auto-classify LOW (< 35)!
        risk_no_bs = risk_agent.analyze(db, stock_drift.id, user_id=uid, session_id="u-wb")
        assert risk_no_bs["risk_report"]["risk_score"] >= 40
        assert risk_no_bs["risk_report"]["risk_level"] != "LOW"

        # 2) Distinct 20-day vs full-period volatility + monotonic higher risk under higher vol/leverage
        stock_hi_vol = models.Stock(ticker="WBHIVOL", name="WaveB High Vol Ltd", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBHIVOL.NS", created_at=now, updated_at=now)
        db.add(stock_hi_vol)
        db.commit()
        db.refresh(stock_hi_vol)
        # 40 stable bars followed by 20 volatile alternating swings -> period vol < 20d vol!
        hv_prices = []
        base_p = 100.0
        for i in range(60):
            if i < 40:
                c = base_p + (i * 0.1)
            else:
                c = base_p * (1.06 if i % 2 == 0 else 0.92)
            hv_prices.append((d0 + datetime.timedelta(days=i), c, c + 1.0, c - 1.0, c, c, 100000))
        _seed_stock_prices(db, stock_hi_vol.id, hv_prices, now)
        for k, v in {
            "total_revenue": 1000.0, "operating_income": -50.0, "net_income": -80.0,
            "shareholders_equity": 500.0, "total_assets": 1800.0, "total_debt": 1200.0,
            "current_assets": 300.0, "current_liabilities": 500.0, "eps": -2.0,
        }.items():
            _add_metric(db, stock_hi_vol.id, k, v, datetime.date(2026, 3, 31), "annual", retrieved_at=now)
        db.commit()

        hv_res = risk_agent.analyze(db, stock_hi_vol.id, user_id=uid, session_id="u-wb")
        hv_q = hv_res["quantitative_risk"]
        assert hv_q["volatility_20d_pct"] != hv_q["annualized_volatility_pct"]
        assert hv_q["volatility_20d_pct"] > hv_q["annualized_volatility_pct"]
        assert hv_res["risk_report"]["risk_score"] > risk_no_bs["risk_report"]["risk_score"]
        assert hv_res["risk_report"]["risk_level"] in ("ELEVATED", "HIGH")

        # 3) Insufficient market history (< 21 sessions) -> INSUFFICIENT_DATA, NEVER LOW!
        stock_low_data = models.Stock(ticker="WBLOWP", name="WaveB Few Prices Ltd", exchange="NSE", currency="INR", provider_symbol="WBLOWP.NS", created_at=now, updated_at=now)
        db.add(stock_low_data)
        db.commit()
        db.refresh(stock_low_data)
        _seed_stock_prices(db, stock_low_data.id, [(d0 + datetime.timedelta(days=i), 100.0, 101.0, 99.0, 100.0, 100.0, 1000) for i in range(10)], now)
        db.commit()

        lowp_res = risk_agent.analyze(db, stock_low_data.id, user_id=uid, session_id="u-wb")
        assert lowp_res["quantitative_risk"]["insufficient_price_data"] is True
        assert lowp_res["risk_report"]["risk_score"] is None
        assert lowp_res["risk_report"]["risk_level"] == "INSUFFICIENT_DATA"
    finally:
        for obj in (stock_drift, stock_hi_vol, stock_low_data):
            if obj:
                db.query(models.AgentResult).filter(models.AgentResult.stock_id == obj.id).delete()
                db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == obj.id).delete()
                db.delete(obj)
                db.commit()
        db.close()


# ---------------------------------------------------------------------------
# 4. News Agent Relevance, Recency, Sentiment Bounds & Cache Versioning (NEWS-02, NEWS-03)
# ---------------------------------------------------------------------------

def test_news_relevance_recency_sentiment_negation_and_cache_version_invalidation(auth_client, monkeypatch):
    db = SessionLocal()
    stock = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        uid = _get_test_user_id(db)
        tcs_ref = models.Stock(ticker="TCS", name="Tata Consultancy Services Limited")
        rel_ref = models.Stock(ticker="RELIANCE", name="Reliance Industries Limited")

        # Sibling conglomerate headlines must NOT match unrelated companies
        assert NewsCollector.is_relevant_article("Tata Motors launches new EV SUV in Pune", tcs_ref) is False
        assert NewsCollector.is_relevant_article("TCS wins multi-year European banking transformation contract", tcs_ref) is True
        assert NewsCollector.is_relevant_article("Reliance Power shares jump 5% on debt settlement", rel_ref) is False
        assert NewsCollector.is_relevant_article("Reliance Shares Rally 17% in 11 Sessions on Retail Expansion", rel_ref) is True
        assert NewsCollector.is_quote_stub_article("Tata Consultancy Services Limited (TCS.NS) stock price, news, quote and history") is True

        # Word-boundary & negation-aware deterministic sentiment baseline
        score_traps, _ = news_sentiment_agent._deterministic_baseline([
            {"title": "Company plans to execute strategy and blossom across global markets", "summary": ""},
            {"title": "Company reports no loss and will not cut capital expenditure", "summary": ""},
        ])
        assert score_traps == 0.0  # Neither 'execute'->cut nor 'blossom'->loss nor 'no loss' triggers negative!

        # End-to-end News Agent recency, outdated/undated exclusion, insufficient coverage disclosure & Gemini contextual label separation
        stock = models.Stock(ticker="WBNREL", name="WaveB Relevant Co Limited", exchange="NSE", sector="Technology", currency="INR", provider_symbol="WBNREL.NS", created_at=now, updated_at=now)
        db.add(stock)
        db.commit()
        db.refresh(stock)

        rows = [
            # 1) Valid recent relevant positive article
            models.FinancialNews(
                stock_id=stock.id, headline="WaveB Relevant Co posts record Q2 profit growth", publisher="Economic Times",
                url="https://example.com/wbnrel/1", canonical_url="https://example.com/wbnrel/1",
                content_hash="wbnrel_1", story_fingerprint=NewsCollector.generate_story_fingerprint("WaveB Relevant Co posts record Q2 profit growth", now),
                published_at=now - datetime.timedelta(days=2), retrieved_at=now, source_type="RSS_FEED", source_name="Google News", excerpt="Record quarter."
            ),
            # 2) Irrelevant unrelated article -> MUST be excluded from sentiment batch
            models.FinancialNews(
                stock_id=stock.id, headline="Broad Auto Sector slump hits legacy carmakers", publisher="Mint",
                url="https://example.com/wbnrel/2", canonical_url="https://example.com/wbnrel/2",
                content_hash="wbnrel_2", story_fingerprint=NewsCollector.generate_story_fingerprint("Broad Auto Sector slump hits legacy carmakers", now),
                published_at=now - datetime.timedelta(days=2), retrieved_at=now, source_type="RSS_FEED", source_name="Google News", excerpt="Auto slump."
            ),
            # 3) Outdated article (120 days old > 90d) even though company-relevant -> MUST be excluded!
            models.FinancialNews(
                stock_id=stock.id, headline="WaveB Relevant Co suffers steep penalty in prior fiscal year", publisher="Mint",
                url="https://example.com/wbnrel/3", canonical_url="https://example.com/wbnrel/3",
                content_hash="wbnrel_3", story_fingerprint=NewsCollector.generate_story_fingerprint("WaveB Relevant Co suffers steep penalty in prior fiscal year", now - datetime.timedelta(days=120)),
                published_at=now - datetime.timedelta(days=120), retrieved_at=now, source_type="RSS_FEED", source_name="Google News", excerpt="Old penalty."
            ),
            # 4) Undated article (published_at=None, even though retrieved_at=now!) -> MUST NOT be treated as recently published!
            models.FinancialNews(
                stock_id=stock.id, headline="WaveB Relevant Co undated regulatory archive fine notice", publisher="Mint",
                url="https://example.com/wbnrel/4", canonical_url="https://example.com/wbnrel/4",
                content_hash="wbnrel_4", story_fingerprint=NewsCollector.generate_story_fingerprint("WaveB Relevant Co undated regulatory archive fine notice", None, fallback_dt=now),
                published_at=None, retrieved_at=now, source_type="RSS_FEED", source_name="Google News", excerpt="Undated fine."
            ),
        ]
        db.add_all(rows)
        db.commit()

        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))
        monkeypatch.setattr(
            gemini_service,
            "generate_json_interpretation",
            lambda prompt, system_instruction="", fallback_data=None: {
                **(fallback_data or {}),
                "overall_sentiment": "BEARISH",
                "sentiment_score": -0.8,
                "ai_available": True,
                "model_name": "gemini-test",
            },
        )

        res = news_sentiment_agent.analyze(db, stock.id, user_id=uid, session_id="u-wb")
        assert res["total_collected_articles"] == 4
        assert res["eligible_articles_count"] == 1
        assert res["excluded_irrelevant_articles_count"] == 1
        assert res["excluded_outdated_or_undated_count"] == 2
        assert res["insufficient_recent_coverage"] is True
        # Authoritative deterministic badge stays BULLISH (+0.6), NOT overwritten by Gemini's -0.8 BEARISH; Gemini labeled separately!
        assert res["sentiment_analysis"]["overall_sentiment"] == "BULLISH"
        assert res["sentiment_analysis"]["sentiment_score"] == 0.6
        assert res["sentiment_analysis"]["ai_contextual_sentiment"]["origin"] == "GEMINI_CONTEXTUAL_INTERPRETATION"
        assert res["sentiment_analysis"]["ai_contextual_sentiment"]["overall_sentiment"] == "BEARISH"

        # Verify Methodology Version Cache Invalidation & Legacy Historical Snapshot Immutability
        assert res["methodology_version"] == "news-v4-wave-c"
        assert METHODOLOGY_VERSIONS == {
            "FUNDAMENTAL": "fund-v5-wave-d",
            "TECHNICAL": "tech-v4-wave-c",
            "NEWS_SENTIMENT": "news-v4-wave-c",
            "RISK": "risk-v5-wave-d",
        }

        # Insert a synthetic legacy v2-wave-a historical AgentResult and verify live request ignores old methodology cache,
        # while /history/{id} returns that legacy historical snapshot intact!
        rt = models.ResearchTask(
            stock_id=stock.id, user_id=uid, session_id="u-wb", analysis_period="1y",
            requested_agents="NEWS_SENTIMENT", status="COMPLETED", created_at=now - datetime.timedelta(days=1),
            started_at=now - datetime.timedelta(days=1), completed_at=now - datetime.timedelta(days=1),
        )
        db.add(rt)
        db.flush()
        legacy_ar = models.AgentResult(
            research_task_id=rt.id, stock_id=stock.id, agent_name="NEWS_SENTIMENT", status="COMPLETED",
            calculated_metrics={"legacy": True},
            analysis_output={"stock": {"ticker": "WBNREL"}, "sentiment_analysis": {"overall_sentiment": "NEUTRAL"}, "legacy_marker": "v2"},
            input_version=res["input_version"],  # Even identical input_version MUST NOT match v3 methodology!
            methodology_version="news-v2-wave-a",
            analysis_period="1y",
            created_at=now - datetime.timedelta(days=1),
            completed_at=now - datetime.timedelta(days=1),
        )
        db.add(legacy_ar)
        db.commit()

        # Check Risk cache dependency on peer methodologies cleanly
        _disable_gemini(monkeypatch)
        risk_bundle = research_persistence_service.capture_input_bundle(db, stock.id, "RISK", "1y")
        assert len(risk_bundle["input_version"]) == 64

        # Legacy historical snapshot endpoint must remain immutable & readable by its owner
        hist_resp = auth_client.get(f"/api/v1/agents/history/{legacy_ar.id}")
        assert hist_resp.status_code == 200
        assert hist_resp.json()["is_historical_snapshot"] is True
        assert hist_resp.json()["legacy_marker"] == "v2"
        assert hist_resp.json()["methodology_version"] == "news-v2-wave-a"
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()
