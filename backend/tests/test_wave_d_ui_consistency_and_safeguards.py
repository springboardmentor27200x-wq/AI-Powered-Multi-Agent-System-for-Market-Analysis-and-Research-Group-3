"""Phase 2 Wave D UI/API Consistency and Carry-Forward Safeguard Tests (stock_analyst_test).

Covers:
  - UI-02: SQL period date filtering (1mo..5y), full-history SMA 20/50/200 continuity on 1mo slice,
           expansion backfill on missing horizons, incomplete coverage disclosure, provider failure
           fallback preserving stored OHLCV rows, weekend-aware EOD freshness, and decoupled periods.
  - UI-03: Immutable historical snapshot retrieval (?result_id / GET /agents/history/{id}),
           zero Gemini invocation on reopen, zero duplicate ResearchTask/AgentResult rows,
           cross-user isolation (403/404), Quick Select/History telemetry separation vs SearchHistory.
  - Wave C Carry-Forward Safeguards #1..#5:
      #1 Provisional/incompatible ROA (value=None, excluded from _score_fundamental_assessment)
      #2 Explicit period_end & older BVPS fallback disclosure
      #3 Rapid intentional repeat searches allowed with distinct search_action_id vs omitted retry dedup
      #4 SharedAgentOutputContract across fresh, cached, fallback, insufficient data, legacy snapshots
      #5 Real stored source_references grounded in DB evidence without fabricated URLs
"""

import datetime
import pytest

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.api.routes.market_data import _evaluate_market_freshness
from backend.app.schemas.agents import build_shared_agent_contract
from backend.app.schemas.search_history import SearchHistoryCreate
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import GeminiService
from backend.app.services.research_persistence_service import (
    METHODOLOGY_VERSIONS,
    research_persistence_service,
)
from backend.app.services.search_history_service import search_history_service
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _seed_market_series(db, stock_id: int, total_sessions: int = 250, start_date=None):
    """Seeds realistic deterministic daily OHLCV rows spanning ~1y calendar window."""
    now = datetime.datetime.now(datetime.timezone.utc)
    if start_date is None:
        start_date = datetime.date.today() - datetime.timedelta(days=360)
    cur = start_date
    seeded = []
    idx = 0
    while idx < total_sessions:
        if cur.weekday() < 5:
            raw_c = round(1000.0 + idx * 1.5, 2)
            # Diverge adj_close from close cleanly (dividend/split style multiplier)
            adj_c = round(raw_c * 0.92, 2)
            db.add(
                models.MarketPrice(
                    stock_id=stock_id,
                    date=cur,
                    open=round(raw_c - 4.0, 2),
                    high=round(raw_c + 8.0, 2),
                    low=round(raw_c - 7.0, 2),
                    close=raw_c,
                    adj_close=adj_c,
                    volume=150000 + idx * 500,
                    source="wave_d_test",
                    retrieved_at=now,
                )
            )
            seeded.append(cur)
            idx += 1
        cur += datetime.timedelta(days=1)
    return seeded


# ---------------------------------------------------------------------------
# UI-02: Market Data Period Filtering, Backfill, Freshness, & Chart SMAs
# ---------------------------------------------------------------------------

def test_market_data_period_filtering_full_history_sma_and_backfill_fallback(auth_client, monkeypatch):
    db = SessionLocal()
    stock = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        stock = models.Stock(
            ticker="WDMKT",
            name="WaveD Market Test Ltd",
            exchange="NSE",
            sector="Technology",
            currency="INR",
            provider_symbol="WDMKT.NS",
            created_at=now,
            updated_at=now,
        )
        db.add(stock)
        db.commit()
        db.refresh(stock)

        # End series within the current weekday window so freshness is CURRENT_EOD
        start_d = datetime.date.today() - datetime.timedelta(days=355)
        dates = _seed_market_series(db, stock.id, total_sessions=240, start_date=start_d)
        db.commit()
        avail_start = dates[0]
        avail_end = dates[-1]

        # Stub background refresh unless intentionally testing backfill
        backfill_calls = []

        def _mock_ensure(_db, _stk, period="1y", **_kwargs):
            backfill_calls.append(period)
            if period == "5y":
                raise RuntimeError("Simulated provider timeout on 5y backfill")
            return {"status": "ok"}

        monkeypatch.setattr(data_service, "ensure_stock_data_available", _mock_ensure)

        # 1. Verify 1mo strictly filters SQL date range AND retains SMA-200 computed from preceding history
        res_1mo = auth_client.get(f"/api/v1/market-data/{stock.id}?period=1mo&auto_fetch=false")
        assert res_1mo.status_code == 200
        d1 = res_1mo.json()
        assert d1["requested_period"] == "1mo"
        assert d1["total_stored_sessions"] == 240
        assert d1["summary"]["total_stored_sessions"] == 240
        assert 15 <= len(d1["prices"]) <= 26
        # A 1-month calendar period spans up to 31 days across 31-day months (e.g., Oct 19 to Nov 19)
        assert d1["prices"][0]["date"] >= (avail_end - datetime.timedelta(days=31)).isoformat()
        # Crucially: even the first bar in 1mo MUST carry valid SMA-20/50/200 from stored 240-day history!
        first_bar = d1["prices"][0]
        assert first_bar["sma_20"] is not None
        assert first_bar["sma_50"] is not None
        assert first_bar["sma_200"] is not None
        assert first_bar["sma_20_adj"] is not None
        assert first_bar["sma_20"] != first_bar["sma_20_adj"]

        # 2. Verify 3mo > 1mo and 1y == all 240 sessions
        res_3mo = auth_client.get(f"/api/v1/market-data/{stock.id}?period=3mo&auto_fetch=false")
        res_1y = auth_client.get(f"/api/v1/market-data/{stock.id}?period=1y&auto_fetch=false")
        assert res_3mo.status_code == 200 and res_1y.status_code == 200
        d3 = res_3mo.json()
        d1y = res_1y.json()
        assert len(d1["prices"]) < len(d3["prices"]) < len(d1y["prices"])
        assert len(d1y["prices"]) == 240
        assert d1y["available_start_date"] == avail_start.isoformat()
        assert d1y["available_end_date"] == avail_end.isoformat()

        # 3. Requesting 5y triggers automatic backfill; simulated provider failure preserves stored rows
        res_5y = auth_client.get(f"/api/v1/market-data/{stock.id}?period=5y&auto_fetch=true")
        assert res_5y.status_code == 200
        d5y = res_5y.json()
        assert "5y" in backfill_calls
        assert d5y["incomplete_coverage"] is True
        assert "5Y" in (d5y["coverage_note"] or "")
        assert d5y["provider_warning"] is not None
        # Stored 240 OHLCV records must remain completely intact (never wiped/synthesized)
        assert len(d5y["prices"]) == 240
        assert d5y["total_stored_sessions"] == 240
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()


def test_market_data_weekend_and_stale_freshness_evaluation():
    # Saturday 10:00 UTC evaluating Friday EOD close -> weekday_lag=0 -> CURRENT_EOD
    sat_now = datetime.datetime(2026, 12, 5, 10, 0, tzinfo=datetime.timezone.utc)
    fri_eod = datetime.date(2026, 12, 4)
    sat_eval = _evaluate_market_freshness(fri_eod, sat_now, sat_now)
    assert sat_eval["freshness_status"] == "CURRENT_EOD"
    assert sat_eval["is_stale"] is False

    # Sunday evaluating Friday EOD close -> weekday_lag=0 -> CURRENT_EOD
    sun_now = datetime.datetime(2026, 12, 6, 10, 0, tzinfo=datetime.timezone.utc)
    sun_eval = _evaluate_market_freshness(fri_eod, sun_now, sun_now)
    assert sun_eval["freshness_status"] == "CURRENT_EOD"
    assert sun_eval["is_stale"] is False

    # Monday morning evaluating Friday EOD close -> weekday_lag=3 -> RECENT_TRADING_DAY (still fresh/non-stale)
    mon_now = datetime.datetime(2026, 12, 7, 6, 0, tzinfo=datetime.timezone.utc)
    mon_eval = _evaluate_market_freshness(fri_eod, mon_now, mon_now)
    assert mon_eval["freshness_status"] == "RECENT_TRADING_DAY"
    assert mon_eval["is_stale"] is False

    # Missing >2 weeks -> STALE
    old_eod = datetime.date(2026, 11, 10)
    stale_eval = _evaluate_market_freshness(old_eod, sat_now, sat_now)
    assert stale_eval["freshness_status"] == "STALE"
    assert stale_eval["is_stale"] is True


# ---------------------------------------------------------------------------
# UI-03: Historical Snapshot Reopen, Cross-User Auth, Zero Gemini Calls & Telemetry
# ---------------------------------------------------------------------------

def test_historical_snapshot_reopen_immutability_and_telemetry_separation(auth_client, monkeypatch):
    from fastapi.testclient import TestClient
    from backend.app.main import app
    from backend.app.services.auth_service import auth_service

    db = SessionLocal()
    stock = None
    legacy_row = None
    other_user = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        other_user = models.User(
            full_name="Other Analyst",
            email="other.wave.d@test.local",
            password_hash=auth_service.hash_password("OtherAnalyst2026!"),
            organization="Other Desk",
            professional_role="Analyst",
            role="USER",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        db.add(other_user)
        db.commit()
        db.refresh(other_user)
        stock = models.Stock(
            ticker="WDHIST",
            name="WaveD Historical Ltd",
            exchange="NSE",
            sector="Financials",
            currency="INR",
            provider_symbol="WDHIST.NS",
            created_at=now,
            updated_at=now,
        )
        db.add(stock)
        db.commit()
        db.refresh(stock)

        # Persist legacy pre-Wave-D snapshot (missing input_version / no agent_contract inside JSON)
        legacy_payload = {
            "stock": {"id": stock.id, "ticker": "WDHIST", "name": "WaveD Historical Ltd", "exchange": "NSE"},
            "reporting_period": "FY2025",
            "computed_ratios": {
                "roe": {"value": 19.25, "formatted": "19.25%", "label": "Return on Equity"}
            },
            "interpretation": {
                "summary": "Legacy persisted thesis preserved verbatim for audit inspection.",
                "overall_fundamental_verdict": "STRONG",
                "assessment_score_100": 82,
                "ai_available": True,
                "key_findings": ["Legacy finding preserved"],
                "source_references": ["Annual Report FY25"],
            },
            "metrics_available": 1,
        }
        task_row = models.ResearchTask(
            stock_id=stock.id,
            user_id=analyst.id,
            session_id=f"user-{analyst.id}",
            analysis_period="1y",
            requested_agents="FUNDAMENTAL",
            status="COMPLETED",
            created_at=now - datetime.timedelta(days=45),
            started_at=now - datetime.timedelta(days=45),
            completed_at=now - datetime.timedelta(days=45),
        )
        db.add(task_row)
        db.commit()
        db.refresh(task_row)

        legacy_row = models.AgentResult(
            research_task_id=task_row.id,
            stock_id=stock.id,
            agent_name="FUNDAMENTAL",
            analysis_period="1y",
            input_version=None,
            methodology_version=None,
            analysis_output=legacy_payload,
            created_at=now - datetime.timedelta(days=45),
        )
        db.add(legacy_row)
        db.commit()
        db.refresh(legacy_row)

        gemini_calls = []

        def _forbid_gemini(*_args, **_kwargs):
            gemini_calls.append(True)
            raise AssertionError("Gemini MUST NOT be invoked when reopening a historical snapshot!")

        monkeypatch.setattr(GeminiService, "generate_json_interpretation", _forbid_gemini)

        pre_result_count = db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).count()
        pre_task_count = db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).count()

        # Reopen historical snapshot as owner
        resp = auth_client.get(f"/api/v1/agents/history/{legacy_row.id}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["result_id"] == legacy_row.id
        assert body["is_historical_snapshot"] is True
        assert body["is_persisted_result"] is True
        assert body["agent_name"] == "FUNDAMENTAL"
        assert body["stock"]["ticker"] == "WDHIST"
        assert body["interpretation"]["summary"] == "Legacy persisted thesis preserved verbatim for audit inspection."
        # Safeguard #4: preserve_missing_legacy_meta=True -> MUST NOT invent missing input_version or methodology_version!
        assert body["methodology_version"] is None
        assert body["input_version"] is None
        contract = body["agent_contract"]
        assert contract["input_snapshot_id"] is None
        assert contract["methodology_version"] is None
        assert contract["execution_status"] == "COMPLETED"

        assert gemini_calls == []
        assert db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).count() == pre_result_count
        assert db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).count() == pre_task_count

        # Cross-user access denied cleanly for non-admin users (403 Forbidden)
        other_client = TestClient(app, headers={"Origin": "http://testserver"})
        login_res = other_client.post("/api/v1/auth/login", json={"email": "other.wave.d@test.local", "password": "OtherAnalyst2026!"})
        assert login_res.status_code == 200
        cross_resp = other_client.get(f"/api/v1/agents/history/{legacy_row.id}")
        assert cross_resp.status_code == 403

        # Selection from RESEARCH_HISTORY writes to WorkspaceSelectionEvent, NOT SearchHistory
        sh_before = db.query(models.SearchHistory).filter(models.SearchHistory.user_id == analyst.id).count()
        ws_before = db.query(models.WorkspaceSelectionEvent).filter(models.WorkspaceSelectionEvent.user_id == analyst.id).count()
        sel_resp = auth_client.post(f"/api/v1/stocks/select?ticker=WDHIST&exchange=NSE&source_surface=RESEARCH_HISTORY")
        assert sel_resp.status_code == 200
        assert db.query(models.SearchHistory).filter(models.SearchHistory.user_id == analyst.id).count() == sh_before
        assert db.query(models.WorkspaceSelectionEvent).filter(models.WorkspaceSelectionEvent.user_id == analyst.id).count() == ws_before + 1
    finally:
        if legacy_row:
            db.delete(legacy_row)
            db.commit()
        if stock:
            db.delete(stock)
            db.commit()
        if other_user:
            db.delete(other_user)
            db.commit()
        db.close()


# ---------------------------------------------------------------------------
# Wave C Carry-Forward Safeguards #1..#5
# ---------------------------------------------------------------------------

def test_safeguard_1_and_2_provisional_roa_exclusion_and_bvps_period_disclosure(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        stock = models.Stock(
            ticker="WDPROVR",
            name="WaveD Provisional ROA Ltd",
            exchange="NSE",
            sector="Energy",
            currency="INR",
            provider_symbol="WDPROVR.NS",
            created_at=now,
            updated_at=now,
        )
        db.add(stock)
        db.commit()
        db.refresh(stock)

        # Latest price
        db.add(
            models.MarketPrice(
                stock_id=stock.id,
                date=datetime.date(2026, 12, 4),
                open=990.0,
                high=1010.0,
                low=985.0,
                close=1000.0,
                adj_close=1000.0,
                volume=50000,
                source="nse_verified_feed",
                retrieved_at=now,
            )
        )

        # Annual FY26 financials + older FY25 BVPS (Safeguard #2) + large NCI gap (Safeguard #1)
        fy26 = datetime.date(2026, 3, 31)
        fy25 = datetime.date(2025, 3, 31)
        annual_fy26 = {
            "total_revenue": 1000.0,
            "operating_income": 200.0,
            "net_income": 120.0,
            "gross_profit": 400.0,
            "shareholders_equity": 1000.0,
            "total_assets": 2500.0,
            "total_liabilities": 1100.0,  # Implied NCI = 2500 - 1100 - 1000 = 400 (16% of assets >= 2%!)
            "total_debt": 200.0,
            "current_assets": 600.0,
            "current_liabilities": 300.0,
            "eps": 20.0,
        }
        for k, v in annual_fy26.items():
            db.add(models.FinancialMetric(
                stock_id=stock.id,
                metric_name=k,
                metric_value=v,
                currency="INR",
                unit="standard",
                period_end=fy26,
                period_type="annual",
                reporting_basis="consolidated",
                source_name="bse_filing_sync",
                retrieved_at=now,
                validation_status="VALID",
            ))
        # Prior FY25 BVPS only (missing in FY26 -> triggers older BVPS fallback!)
        db.add(models.FinancialMetric(
            stock_id=stock.id,
            metric_name="book_value_per_share",
            metric_value=250.0,
            currency="INR",
            unit="standard",
            period_end=fy25,
            period_type="annual",
            reporting_basis="consolidated",
            source_name="bse_filing_sync",
            retrieved_at=now,
            validation_status="VALID",
        ))
        # Prior FY25 revenue & net_income + equity/assets for avg denominators
        for k, v in {"total_revenue": 800.0, "net_income": 100.0, "shareholders_equity": 900.0, "total_assets": 2100.0}.items():
            db.add(models.FinancialMetric(
                stock_id=stock.id,
                metric_name=k,
                metric_value=v,
                currency="INR",
                unit="standard",
                period_end=fy25,
                period_type="annual",
                reporting_basis="consolidated",
                source_name="bse_filing_sync",
                retrieved_at=now,
                validation_status="VALID",
            ))
        db.commit()

        snap = fundamental_agent.compute_deterministic_snapshot(db, stock.id)
        ratios = snap["computed_ratios"]

        # Safeguard #1: ROA marked provisional, value=None, excluded from _score_fundamental_assessment
        roa = ratios["roa"]
        assert roa["value"] is None
        assert roa["is_provisional"] is True
        assert roa["accounting_compatible"] is False
        assert roa["provisional_value"] is not None
        assert "Provisional" in (roa["formatted"] or "")
        assert "NCI" in (roa["method"] or "")

        # Verify directly that _score_fundamental_assessment assigns identical score with provisional roa vs no roa key!
        ratios_no_roa = {k: v for k, v in ratios.items() if k != "roa"}
        v_a, meta_a = fundamental_agent._score_fundamental_assessment(stock, ratios, snap["calculation_details"])
        v_b, meta_b = fundamental_agent._score_fundamental_assessment(stock, ratios_no_roa, snap["calculation_details"])
        assert v_a == v_b
        assert meta_a["score_100"] == meta_b["score_100"]

        # Safeguard #2: Explicit period_end and older BVPS fallback disclosure preserved
        assert ratios["roe"]["period_end"] == "2026-03-31"
        assert ratios["roa"]["period_end"] == "2026-03-31"
        assert ratios["pb_ratio"]["value"] == 4.0  # 1000 / 250
        assert ratios["pb_ratio"]["uses_older_bvps_fallback"] is True
        assert ratios["pb_ratio"]["period_end"] == "2025-03-31"
        assert "2025-03-31" in (ratios["pb_ratio"]["method"] or "")
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()


def test_safeguard_3_intentional_repeat_searches_vs_retry_dedup():
    db = SessionLocal()
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        # 1. Distinct search_action_ids for identical query MUST BOTH persist (intentional repeat search)
        e1 = search_history_service.record_search(
            db,
            SearchHistoryCreate(
                session_id="sess-d",
                search_query="RELIANCE",
                exchange="NSE",
                result_count=1,
                status="SUCCESS",
                search_action_id="wd-repeat-1",
            ),
            user_id=analyst.id,
        )
        e2 = search_history_service.record_search(
            db,
            SearchHistoryCreate(
                session_id="sess-d",
                search_query="RELIANCE",
                exchange="NSE",
                result_count=1,
                status="SUCCESS",
                search_action_id="wd-repeat-2",
            ),
            user_id=analyst.id,
        )
        assert e1.id != e2.id

        # Same search_action_id IS idempotently deduplicated
        e1_dup = search_history_service.record_search(
            db,
            SearchHistoryCreate(
                session_id="sess-d",
                search_query="RELIANCE",
                exchange="NSE",
                result_count=1,
                status="SUCCESS",
                search_action_id="wd-repeat-1",
            ),
            user_id=analyst.id,
        )
        assert e1_dup.id == e1.id

        # 2. Rapid omitted search_action_id retry within 5s deduplicates
        o1 = search_history_service.record_search(
            db,
            SearchHistoryCreate(
                session_id="sess-d",
                search_query="TCS",
                exchange="NSE",
                result_count=1,
                status="SUCCESS",
                search_action_id=None,
            ),
            user_id=analyst.id,
        )
        o2 = search_history_service.record_search(
            db,
            SearchHistoryCreate(
                session_id="sess-d",
                search_query="TCS",
                exchange="NSE",
                result_count=1,
                status="SUCCESS",
                search_action_id=None,
            ),
            user_id=analyst.id,
        )
        assert o1.id == o2.id
    finally:
        db.query(models.SearchHistory).filter(models.SearchHistory.session_id == "sess-d").delete()
        db.commit()
        db.close()


def test_safeguard_4_and_5_shared_contract_modes_and_grounded_source_references(monkeypatch):
    db = SessionLocal()
    stock = None
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock = models.Stock(
            ticker="WDCONT",
            name="WaveD Contract Ltd",
            exchange="NSE",
            sector="Technology",
            currency="INR",
            provider_symbol="WDCONT.NS",
            created_at=now,
            updated_at=now,
        )
        db.add(stock)
        db.commit()
        db.refresh(stock)

        # Seed minimal financial metrics + document + 25 OHLCV rows (so Technical >=20 & Fund valid, Risk >=30 later)
        db.add(models.FinancialMetric(
            stock_id=stock.id, metric_name="total_revenue", metric_value=500.0,
            currency="INR", unit="standard", period_end=datetime.date(2026, 3, 31),
            period_type="annual", reporting_basis="consolidated", source_name="nse_verified_api",
            retrieved_at=now, validation_status="VALID",
        ))
        db.add(models.FinancialDocument(
            stock_id=stock.id, document_type="ANNUAL_REPORT", title="FY26 Audited Filing",
            source_url="https://example.org/fy26.pdf", source_name="NSE_DISCLOSURE",
            publication_date=datetime.date(2026, 5, 1), extraction_status="SUCCESS", retrieved_at=now,
        ))
        db.add(models.FinancialNews(
            stock_id=stock.id, headline="WaveD Contract posts strong Q4 margins",
            url="https://financial-press.example.org/waved-q4", publisher="Mint",
            source_name="google_news_rss", source_type="RSS",
            content_hash="wdcont-hash-1", story_fingerprint="wdcont-fp-1",
            published_at=now - datetime.timedelta(days=5), retrieved_at=now,
            excerpt="Strong order wins lifted quarterly revenue cleanly.",
        ))
        _seed_market_series(db, stock.id, total_sessions=35, start_date=datetime.date.today() - datetime.timedelta(days=55))
        db.commit()

        # Mock Gemini returning BOGUS source_references -> MUST be stripped/overridden with grounded DB evidence!
        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))

        def _fake_gemini(_self, prompt, system_instruction, fallback_data, response_schema=None):
            name = response_schema.__name__ if response_schema else ""
            if name == "FundamentalGeminiSchema":
                payload = {
                    "summary": "Mocked fundamental AI narrative over DB filings.",
                    "key_findings": ["Revenue base verified"],
                    "positive_factors": ["Consistent revenues"],
                    "concerns": [],
                    "limitations": [],
                    "source_references": ["https://fake-hallucinated-url.invalid/report"],
                    "profitability_analysis": "Healthy margins.",
                    "balance_sheet_health": "Stable structure.",
                    "growth_trajectory": "Steady execution.",
                    "overall_fundamental_verdict": "WEAK",
                }
            elif name == "TechnicalGeminiSchema":
                payload = {
                    "summary": "Mocked technical AI commentary for WaveD Contract Ltd.",
                    "key_findings": ["Trend established"],
                    "positive_factors": ["Price momentum"],
                    "concerns": [],
                    "limitations": [],
                    "source_references": ["Fabricated Bloomberg Link"],
                    "trend_assessment": "Upward slope",
                    "momentum_assessment": "Neutral RSI",
                    "volatility_and_levels": "Support below",
                    "overall_technical_bias": "BEARISH",
                }
            elif name == "NewsGeminiSchema":
                payload = {
                    "summary": "Mocked sentiment AI commentary.",
                    "key_findings": ["Positive earnings news"],
                    "positive_factors": ["Margin beat"],
                    "concerns": [],
                    "limitations": [],
                    "source_references": ["Hallucinated Blog"],
                    "dominant_narratives": ["Order growth"],
                    "key_corporate_events": ["Q4 Results"],
                    "overall_sentiment": "NEGATIVE",
                    "sentiment_score": -0.9,
                }
            else:
                payload = {
                    "summary": "Mocked risk AI commentary.",
                    "key_findings": ["Moderate variance"],
                    "positive_factors": ["Low drawdown"],
                    "concerns": [],
                    "limitations": [],
                    "source_references": ["Invented Rating Report"],
                    "risk_score": 99,
                    "risk_level": "HIGH",
                    "primary_risk_factors": ["Volatility"],
                    "scenario_stress_tests": [{"scenario": "Rate hike", "potential_impact": "Minor sensitivity"}],
                    "cross_agent_divergences": [],
                    "overall_recommendation": "HIGH_CAUTION",
                }
            payload.update({
                "ai_available": True,
                "model_name": "mock-gemini",
                "analysis_mode": "GEMINI_INTERPRETATION",
                "fallback_reason": None,
                "execution_status": "SUCCESS",
            })
            return payload

        monkeypatch.setattr(GeminiService, "generate_json_interpretation", _fake_gemini)

        # Fresh execution for Fundamental & Technical & News & Risk
        f_res = fundamental_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)
        t_res = technical_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)
        n_res = news_sentiment_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)
        r_res = risk_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)

        assert f_res["methodology_version"] == METHODOLOGY_VERSIONS["FUNDAMENTAL"]
        assert r_res["methodology_version"] == METHODOLOGY_VERSIONS["RISK"]

        for agent_res, expected_name in [
            (f_res, "FUNDAMENTAL"),
            (t_res, "TECHNICAL"),
            (n_res, "NEWS_SENTIMENT"),
            (r_res, "RISK"),
        ]:
            contract = agent_res.get("agent_contract")
            assert contract is not None
            assert contract["agent_name"] == expected_name
            assert contract["execution_status"] in ("COMPLETED", "INSUFFICIENT_DATA", "FALLBACK")
            refs_joined = " | ".join(contract["evidence_references"])
            assert "fake-hallucinated-url.invalid" not in refs_joined
            assert "Fabricated Bloomberg Link" not in refs_joined
            assert "Hallucinated Blog" not in refs_joined
            assert "Invented Rating Report" not in refs_joined

        # Verify Fundamental grounded source references come from real DB records
        f_refs = " | ".join(f_res["interpretation"]["source_references"])
        assert "nse_verified_api" in f_refs or "FY26 Audited Filing" in f_refs
        # Verify News references actual stored Mint URL/source
        n_refs = " | ".join(n_res["sentiment_analysis"]["source_references"])
        assert "Mint" in n_refs or "financial-press.example.org" in n_refs

        # Cached hit contract
        f_cached = fundamental_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=False)
        assert f_cached["is_persisted_result"] is True
        assert f_cached["agent_contract"]["agent_name"] == "FUNDAMENTAL"
        assert f_cached["agent_contract"]["execution_status"] == f_res["agent_contract"]["execution_status"]

        # Fallback execution contract (Gemini disabled)
        _disable_gemini(monkeypatch)
        t_fallback = technical_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)
        assert t_fallback["agent_contract"]["execution_status"] == "FALLBACK"
        assert t_fallback["agent_contract"]["ai_available"] is False

        # Insufficient data contract (<20 OHLCV sessions for Technical -> execution_status == INSUFFICIENT_DATA)
        db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == stock.id).delete()
        db.commit()
        _seed_market_series(db, stock.id, total_sessions=5, start_date=datetime.date.today() - datetime.timedelta(days=10))
        db.commit()
        t_insuff = technical_agent.analyze(db, stock.id, user_id=analyst.id, force_refresh=True)
        assert t_insuff.get("agent_contract") is not None
        assert t_insuff["agent_contract"]["execution_status"] == "INSUFFICIENT_DATA"

        # Legacy snapshot contract preserves None metadata cleanly
        legacy_contract = build_shared_agent_contract(
            "RISK",
            {"stock": {"id": stock.id}, "quantitative_risk": {}, "risk_report": {"risk_score": 40, "risk_level": "MODERATE"}},
            analysis_period="1y",
            input_snapshot_id=None,
            methodology_version=None,
            preserve_missing_legacy_meta=True,
        )
        assert legacy_contract["input_snapshot_id"] is None
        assert legacy_contract["methodology_version"] is None
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()
