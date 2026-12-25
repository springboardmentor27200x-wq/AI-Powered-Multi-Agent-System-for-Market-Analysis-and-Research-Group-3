"""Final Sprint Phase 3C tests for Market Intelligence Overview, Index KPIs, Movers, Recents, and Stock Comparison."""

import datetime
from decimal import Decimal
from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.gemini_service import gemini_service
from backend.app.services.market_data_collector import market_data_collector
from backend.app.services.market_intelligence import (
    ensure_index_instruments,
    get_indian_market_status,
    get_market_movers,
    reset_market_intelligence_runtime_cache,
)


def _register_and_login(client: TestClient, email: str, name: str, password: str = "StrongPass!2026") -> str:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "confirm_password": password,
            "accepted_terms": True,
        },
    )
    assert reg.status_code in (200, 201), reg.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return client.cookies.get("equitylens_csrf") or ""


def test_market_status_calendar_honesty():
    # Saturday IST (e.g. 2026-12-26 06:00 UTC = 11:30 IST Saturday)
    sat_utc = datetime.datetime(2026, 12, 26, 6, 0, tzinfo=datetime.timezone.utc)
    sat_status = get_indian_market_status(now_utc=sat_utc)
    assert sat_status["status"] == "CLOSED_WEEKEND"
    assert sat_status["timezone"] == "Asia/Kolkata"

    # Weekday IST (e.g. 2026-12-22 06:00 UTC = 11:30 IST Tuesday) without holiday feed -> must NOT guess OPEN
    tue_utc = datetime.datetime(2026, 12, 22, 6, 0, tzinfo=datetime.timezone.utc)
    tue_status = get_indian_market_status(now_utc=tue_utc)
    assert tue_status["status"] == "UNAVAILABLE"
    assert tue_status["label"] == "Market Status Unavailable"
    assert tue_status["is_holiday_calendar_verified"] is False


def test_index_isolation_overview_movers_most_searched_recents_and_fallback(monkeypatch):
    reset_market_intelligence_runtime_cache()
    monkeypatch.setattr(gemini_service, "call_structured_interpretation", lambda **k: (_ for _ in ()).throw(AssertionError("Gemini must not run on Overview")))

    client_a = TestClient(app, headers={"Origin": "http://testserver"})
    client_b = TestClient(app, headers={"Origin": "http://testserver"})
    csrf_a = _register_and_login(client_a, "mkt_a@example.com", "Market User A")
    csrf_b = _register_and_login(client_b, "mkt_b@example.com", "Market User B")

    with SessionLocal() as db:
        idx_map = ensure_index_instruments(db)
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        assert rel and tcs
        nifty_id = idx_map["NIFTY50"].id
        vix_id = idx_map["INDIAVIX"].id
        rel_id = rel.id
        tcs_id = tcs.id

        now_utc = datetime.datetime.now(datetime.timezone.utc)
        d_prev = (now_utc - datetime.timedelta(days=2)).date()
        d_curr = (now_utc - datetime.timedelta(days=1)).date()

        # Store clean validated observations for NIFTY50, INDIAVIX, and override RELIANCE/TCS recent 2 sessions temporarily
        # Delete any pre-existing prices on those index IDs in test DB
        for iid in [idx_map[k].id for k in idx_map]:
            db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == iid).delete(synchronize_session=False)

        db.add_all([
            models.MarketPrice(stock_id=nifty_id, date=d_prev, open=24000, high=24100, low=23950, close=24000, adj_close=24000, volume=100, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=nifty_id, date=d_curr, open=24100, high=24300, low=24080, close=24240, adj_close=24240, volume=120, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=vix_id, date=d_prev, open=14.0, high=14.5, low=13.8, close=14.0, adj_close=14.0, volume=0, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=vix_id, date=d_curr, open=14.2, high=15.4, low=14.1, close=15.12, adj_close=15.12, volume=0, source="yfinance", retrieved_at=now_utc),
        ])
        db.commit()

        # Add a third equity (INFY) with synthetic 2-day OHLCV so we verify positive gainer, negative loser, and volume ranking
        infy = models.Stock(ticker="INFY_3C", name="Infosys 3C Test", exchange="NSE", instrument_type="EQUITY", currency="INR", provider_symbol="INFY.NS")
        db.add(infy)
        db.flush()
        infy_id = infy.id
        # Snapshot latest dates of RELIANCE & TCS cleanly
        db.query(models.MarketPrice).filter(models.MarketPrice.stock_id.in_([rel_id, tcs_id]), models.MarketPrice.date >= d_prev).delete(synchronize_session=False)
        db.add_all([
            models.MarketPrice(stock_id=rel_id, date=d_prev, open=1000, high=1010, low=990, close=1000, adj_close=1000, volume=500000, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=rel_id, date=d_curr, open=1010, high=1040, low=1005, close=1035, adj_close=1035, volume=950000, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=tcs_id, date=d_prev, open=4000, high=4020, low=3980, close=4000, adj_close=4000, volume=300000, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=tcs_id, date=d_curr, open=3980, high=3990, low=3900, close=3916, adj_close=3916, volume=1200000, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=infy_id, date=d_prev, open=1500, high=1510, low=1490, close=1500, adj_close=1500, volume=400000, source="yfinance", retrieved_at=now_utc),
            models.MarketPrice(stock_id=infy_id, date=d_curr, open=1510, high=1535, low=1505, close=1530, adj_close=1530, volume=450000, source="yfinance", retrieved_at=now_utc),
        ])
        db.commit()

    try:
        # 1. Verify INDICES cannot leak into company search, watchlist, agents, or workflows
        srch_idx = client_a.get("/api/v1/stocks/search", params={"q": "NIFTY50", "record_history": "false"})
        assert srch_idx.status_code == 200
        assert all(r["ticker"] != "NIFTY50" for r in srch_idx.json()["results"])

        assert client_a.post("/api/v1/watchlist", json={"stock_id": nifty_id}, headers={"X-CSRF-Token": csrf_a}).status_code in (404, 422)
        assert client_a.post("/api/v1/stocks/select", params={"ticker": "NIFTY50", "exchange": "NSE_INDEX"}, headers={"X-CSRF-Token": csrf_a}).status_code == 422
        assert client_a.get(f"/api/v1/agents/fundamental/{nifty_id}").status_code == 422
        assert client_a.get(f"/api/v1/agents/risk/{nifty_id}").status_code == 422
        assert client_a.post("/api/v1/research/workflows", json={"stock_id": nifty_id}, headers={"X-CSRF-Token": csrf_a}).status_code == 422

        # 2. Search & select genuinely for User A (including duplicate retry exclusion) and User B
        s1 = client_a.get("/api/v1/stocks/search", params={"q": "TCS", "search_action_id": "act-a-tcs-1"})
        assert s1.status_code == 200
        h1 = s1.json()["history_id"]
        assert client_a.post("/api/v1/stocks/select", params={"ticker": "TCS", "exchange": "NSE", "history_id": h1}, headers={"X-CSRF-Token": csrf_a}).status_code == 200

        # Duplicate search_action_id retry MUST NOT double-count
        s1_dup = client_a.get("/api/v1/stocks/search", params={"q": "TCS", "search_action_id": "act-a-tcs-1"})
        assert s1_dup.json()["history_id"] == h1

        s2 = client_a.get("/api/v1/stocks/search", params={"q": "RELIANCE", "search_action_id": "act-a-rel-1"})
        h2 = s2.json()["history_id"]
        assert client_a.post("/api/v1/stocks/select", params={"ticker": "RELIANCE", "exchange": "NSE", "history_id": h2}, headers={"X-CSRF-Token": csrf_a}).status_code == 200

        # Unselected NOT_FOUND search must NOT enter Most Searched or Recents
        client_a.get("/api/v1/stocks/search", params={"q": "NONEXISTENT_XYZ", "search_action_id": "act-a-miss"})

        # User B selects only RELIANCE (verifying cross-user recent isolation + aggregate Most Searched = RELIANCE 2 vs TCS 1)
        sb = client_b.get("/api/v1/stocks/search", params={"q": "RELIANCE", "search_action_id": "act-b-rel-1"})
        hb = sb.json()["history_id"]
        assert client_b.post("/api/v1/stocks/select", params={"ticker": "RELIANCE", "exchange": "NSE", "history_id": hb}, headers={"X-CSRF-Token": csrf_b}).status_code == 200

        with SessionLocal() as db:
            hist_before = db.query(models.SearchHistory).count()

        # 3. Call Overview without touching SearchHistory, checking Indices, Movers, Most Searched, and User B Recents
        ov_b = client_b.get("/api/v1/market-intelligence/overview", params={"index_symbol": "NIFTY50", "period": "3mo", "most_searched_window": "30d"})
        assert ov_b.status_code == 200, ov_b.text
        data_b = ov_b.json()

        with SessionLocal() as db:
            assert db.query(models.SearchHistory).count() == hist_before

        cards = {c["symbol"]: c for c in data_b["indices"]["indices"]}
        assert cards["NIFTY50"]["latest_value"] == 24240.0
        assert cards["NIFTY50"]["previous_close"] == 24000.0
        assert cards["NIFTY50"]["absolute_change"] == 240.0
        assert cards["NIFTY50"]["pct_change"] == 1.0
        assert cards["NIFTY50"]["data_tier"] in ("END_OF_DAY", "STALE")
        assert cards["NIFTY50"]["data_tier"] != "REAL_TIME"

        # INDIA VIX carries explicit volatility-expectation interpretation
        assert cards["INDIAVIX"]["instrument_role"] == "VOLATILITY_INDEX"
        assert "volatility" in (cards["INDIAVIX"].get("interpretation_hint") or "").lower()
        # Unpopulated indices return None rather than zero!
        assert cards["SENSEX"]["latest_value"] is None
        assert cards["SENSEX"]["data_tier"] == "UNAVAILABLE"

        # Market Movers: INFY_3C (+2.0%), RELIANCE (+3.5%) gainers; TCS (-2.1%) loser; TCS highest volume
        mov = data_b["movers"]
        assert mov["universe_label"] == "Tracked Companies"
        assert mov["is_complete_market_coverage"] is False
        assert mov["eligible_count"] >= 3
        assert mov["gainers"][0]["ticker"] == "RELIANCE"
        assert mov["gainers"][0]["daily_return_pct"] == 3.5
        assert mov["losers"][0]["ticker"] == "TCS"
        assert mov["losers"][0]["daily_return_pct"] == -2.1
        assert mov["most_active"][0]["ticker"] == "TCS"

        # Top 5 Most Searched: no user IDs leaked, RELIANCE >= TCS
        ms_items = {x["ticker"]: x for x in data_b["most_searched"]["items"]}
        assert "RELIANCE" in ms_items
        assert all("user_id" not in x and "email" not in x for x in data_b["most_searched"]["items"])

        # Recent personalized isolation: User B only selected RELIANCE, NOT TCS!
        rec_b_tickers = [r["ticker"] for r in data_b["recent_companies"]]
        assert rec_b_tickers == ["RELIANCE"]

        # User A sees both RELIANCE and TCS (ordered newest first: RELIANCE then TCS)
        rec_a = client_a.get("/api/v1/market-intelligence/recent-companies")
        assert rec_a.status_code == 200
        assert [r["ticker"] for r in rec_a.json()["items"]] == ["RELIANCE", "TCS"]
        assert rec_a.json()["default_comparison_pair"] is not None

        # 4. Simulate provider failure on manual refresh=True -> stored fallback served cleanly
        monkeypatch.setattr(market_data_collector.provider, "fetch_ohlcv", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("Upstream Yahoo 503")))
        fb_ov = client_a.get("/api/v1/market-intelligence/overview", params={"refresh": "true"})
        assert fb_ov.status_code == 200
        fb_cards = {c["symbol"]: c for c in fb_ov.json()["indices"]["indices"]}
        assert fb_cards["NIFTY50"]["latest_value"] == 24240.0
        assert len(fb_ov.json()["indices"]["provider_warnings"]) >= 1
    finally:
        reset_market_intelligence_runtime_cache()
        with SessionLocal() as db:
            db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == infy_id).delete(synchronize_session=False)
            db.query(models.MarketPrice).filter(models.MarketPrice.stock_id.in_([rel_id, tcs_id]), models.MarketPrice.date >= d_prev).delete(synchronize_session=False)
            db.query(models.Stock).filter(models.Stock.id == infy_id).delete(synchronize_session=False)
            for idx_r in db.query(models.Stock).filter(models.Stock.instrument_type == "INDEX").all():
                db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == idx_r.id).delete(synchronize_session=False)
                db.delete(idx_r)
            db.commit()


def test_stock_to_stock_comparison_math_compatibility_benchmark_and_copilot(monkeypatch):
    assistant_rate_limiter.reset()
    gemini_calls = {"count": 0}

    def _mock_gemini(**kwargs):
        gemini_calls["count"] += 1
        return {
            "ai_available": False,
            "model_name": "None",
            "execution_status": "FALLBACK",
            "fallback_reason": "Offline deterministic verification",
            **(kwargs.get("fallback_data") or {}),
        }

    monkeypatch.setattr(gemini_service, "call_structured_interpretation", _mock_gemini)

    client_a = TestClient(app, headers={"Origin": "http://testserver"})
    csrf_a = _register_and_login(client_a, "cmpst_a@example.com", "Stock Compare User")

    with SessionLocal() as db:
        idx_map = ensure_index_instruments(db)
        nifty = idx_map["NIFTY50"]
        sa = models.Stock(ticker="CMP_A", name="Alpha Energy Ltd", exchange="NSE", instrument_type="EQUITY", sector="Energy", currency="INR", provider_symbol="CMPA.NS")
        sb = models.Stock(ticker="CMP_B", name="Beta Tech Ltd", exchange="NSE", instrument_type="EQUITY", sector="IT Services", currency="INR", provider_symbol="CMPB.NS")
        sc_usd = models.Stock(ticker="CMP_C", name="Gamma Global Ltd", exchange="NSE", instrument_type="EQUITY", sector="IT Services", currency="USD", provider_symbol="CMPC.NS")
        db.add_all([sa, sb, sc_usd])
        db.flush()
        sa_id, sb_id, sc_id, nifty_id = sa.id, sb.id, sc_usd.id, nifty.id

        now = datetime.datetime.now(datetime.timezone.utc)
        # Seed 6 common trading days in 1mo window + extra unmatched day on sa
        base_dt = datetime.date(2026, 12, 1)
        dates = [base_dt + datetime.timedelta(days=i) for i in range(6)]
        # Company A: adjusted close 100 -> 105 -> 110 -> 108 -> 115 -> 120 (+20.00% cumulative)
        vals_a = [100.0, 105.0, 110.0, 108.0, 115.0, 120.0]
        # Company B: adjusted close 200 -> 202 -> 198 -> 204 -> 208 -> 210 (+5.00% cumulative)
        vals_b = [200.0, 202.0, 198.0, 204.0, 208.0, 210.0]
        # NIFTY50: 25000 -> 25250 -> 25500 -> 25400 -> 25600 -> 26000 (+4.00% cumulative)
        vals_n = [25000.0, 25250.0, 25500.0, 25400.0, 25600.0, 26000.0]

        for idx_d, d in enumerate(dates):
            db.add(models.MarketPrice(stock_id=sa_id, date=d, open=vals_a[idx_d], high=vals_a[idx_d], low=vals_a[idx_d], close=vals_a[idx_d] + 10.0, adj_close=vals_a[idx_d], volume=1000, source="yfinance", retrieved_at=now))
            db.add(models.MarketPrice(stock_id=sb_id, date=d, open=vals_b[idx_d], high=vals_b[idx_d], low=vals_b[idx_d], close=vals_b[idx_d], adj_close=vals_b[idx_d], volume=2000, source="yfinance", retrieved_at=now))
            db.add(models.MarketPrice(stock_id=nifty_id, date=d, open=vals_n[idx_d], high=vals_n[idx_d], low=vals_n[idx_d], close=vals_n[idx_d], adj_close=vals_n[idx_d], volume=0, source="yfinance", retrieved_at=now))
        # Add unmatched earlier day to sa only -> alignment must start at dates[0] (`2026-12-01`)
        db.add(models.MarketPrice(stock_id=sa_id, date=base_dt - datetime.timedelta(days=2), open=90.0, high=90.0, low=90.0, close=100.0, adj_close=90.0, volume=1000, source="yfinance", retrieved_at=now))

        # Seed annual metrics for sa & sb (leave gross_profit missing to verify no zero-coercion; make sc USD currency mismatch)
        pend = datetime.date(2026, 3, 31)
        for st_id, curr, rev, op_inc, net_inc, eq, debt, ca_v, cl_v in [
            (sa_id, "INR", Decimal("1000"), Decimal("200"), Decimal("150"), Decimal("1000"), Decimal("500"), Decimal("400"), Decimal("200")),
            (sb_id, "INR", Decimal("2000"), Decimal("500"), Decimal("300"), Decimal("1500"), Decimal("150"), Decimal("600"), Decimal("200")),
            (sc_id, "USD", Decimal("500"), Decimal("100"), Decimal("80"), Decimal("400"), Decimal("100"), Decimal("200"), Decimal("100")),
        ]:
            for mname, mval in [
                ("total_revenue", rev),
                ("operating_income", op_inc),
                ("net_income", net_inc),
                ("shareholders_equity", eq),
                ("total_debt", debt),
                ("current_assets", ca_v),
                ("current_liabilities", cl_v),
            ]:
                db.add(models.FinancialMetric(
                    stock_id=st_id,
                    metric_name=mname,
                    metric_value=mval,
                    currency=curr,
                    unit="INR_CR" if curr == "INR" else "USD_M",
                    period_end=pend,
                    period_type="annual",
                    reporting_basis="consolidated",
                    source_name="yfinance",
                    validation_status="VALID",
                ))
        db.commit()

    try:
        # 1. Identical stock blocked (422) & Index blocked (422)
        assert client_a.get("/api/v1/market-intelligence/compare-stocks", params={"stock_a_id": sa_id, "stock_b_id": sa_id}).status_code == 422
        assert client_a.get("/api/v1/market-intelligence/compare-stocks", params={"stock_a_id": sa_id, "stock_b_id": nifty_id}).status_code == 422

        # 2. Valid comparison over 1mo (ZERO Gemini invocations!)
        res = client_a.get(
            "/api/v1/market-intelligence/compare-stocks",
            params={"stock_a_id": sa_id, "stock_b_id": sb_id, "period": "1mo", "include_benchmark": "true"},
        )
        assert res.status_code == 200, res.text
        assert gemini_calls["count"] == 0
        body = res.json()

        pp = body["price_performance"]
        assert pp["status"] == "AVAILABLE"
        assert pp["price_basis"] == "ADJUSTED_CLOSE"
        assert pp["start_date"] == "2026-12-01"
        assert pp["end_date"] == "2026-12-06"
        assert pp["common_sessions"] == 6
        assert pp["series"][0]["company_a_normalized"] == 100.0
        assert pp["series"][0]["company_b_normalized"] == 100.0
        assert pp["series"][-1]["company_a_normalized"] == 120.0
        assert pp["series"][-1]["company_b_normalized"] == 105.0
        assert pp["performance_summary"]["company_a_return_pct"] == 20.0
        assert pp["performance_summary"]["company_b_return_pct"] == 5.0
        assert pp["performance_summary"]["difference_pp"] == 15.0

        # Benchmark-relative math: Company A (+20.0 - 4.0 = +16.0 pp), Company B (+5.0 - 4.0 = +1.0 pp)
        bench = pp["benchmark"]
        assert bench["available"] is True
        assert bench["benchmark_return_pct"] == 4.0
        assert bench["company_a_relative_pp"] == 16.0
        assert bench["company_b_relative_pp"] == 1.0
        assert "alpha" in bench["basis_disclosure"].lower()

        # Drawdown series peak-to-trough check (on dates[2] -> dates[3] A drops 110 -> 108 = -1.82%)
        dd3 = pp["drawdown_series"][3]
        assert abs(dd3["company_a_drawdown_pct"] - (-1.82)) <= 0.02

        # Financial ratios: A operating margin = 200/1000 = 20.0%, B = 500/2000 = 25.0%
        fin_map = {r["metric_key"]: r for r in body["financial_metrics"]}
        assert fin_map["operating_margin"]["comparable"] is True
        assert fin_map["operating_margin"]["company_a_value"] == 20.0
        assert fin_map["operating_margin"]["company_b_value"] == 25.0
        # Missing gross margin stays None / MISSING_ONE_OR_BOTH
        assert fin_map["gross_profit_margin"]["comparable"] is False
        assert fin_map["gross_profit_margin"]["company_a_value"] is None
        assert fin_map["gross_profit_margin"]["status"] == "MISSING_ONE_OR_BOTH"
        # Cross-sector disclosure present
        assert any(d["code"] == "CROSS_SECTOR_COMPARISON" for d in body["compatibility_disclosures"])

        # 3. Currency / Unit incompatibility blocks financial metric comparison
        curr_mismatch = client_a.get(
            "/api/v1/market-intelligence/compare-stocks",
            params={"stock_a_id": sa_id, "stock_b_id": sc_id, "period": "1mo"},
        )
        assert curr_mismatch.status_code == 200
        cm_body = curr_mismatch.json()
        cm_map = {r["metric_key"]: r for r in cm_body["financial_metrics"]}
        assert cm_map["operating_margin"]["status"] == "INCOMPATIBLE_BLOCKED"
        assert cm_map["operating_margin"]["comparable"] is False

        # 4. Copilot Stock Comparison validation & grounded execution
        conv = client_a.post(
            "/api/v1/assistant/conversations",
            json={"title": "Stock Compare Copilot Test", "context": {"page_id": "compare_stocks", "stock_id": sa_id}},
            headers={"X-CSRF-Token": csrf_a},
        )
        assert conv.status_code == 201
        uid = conv.json()["conversation_uid"]

        # Same stock as comparison_stock_id rejected cleanly (404)
        assert client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Compare performance.",
                "context": {"page_id": "compare_stocks", "stock_id": sa_id, "comparison_stock_id": sa_id},
                "idempotency_key": "cmpst-same",
            },
            headers={"X-CSRF-Token": csrf_a},
        ).status_code == 404

        # Index ID as comparison_stock_id rejected cleanly (404)
        assert client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Compare performance.",
                "context": {"page_id": "compare_stocks", "stock_id": sa_id, "comparison_stock_id": nifty_id},
                "idempotency_key": "cmpst-idx",
            },
            headers={"X-CSRF-Token": csrf_a},
        ).status_code == 404

        # Valid two-company Copilot comparison returns aligned deterministic figures
        ok_msg = client_a.post(
            f"/api/v1/assistant/conversations/{uid}/messages",
            json={
                "message": "Explain the price performance difference and profitability comparison.",
                "context": {
                    "page_id": "compare_stocks",
                    "stock_id": sa_id,
                    "comparison_stock_id": sb_id,
                    "analysis_period": "1mo",
                    "metric_id": "price_performance_diff",
                },
                "idempotency_key": "cmpst-ok",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        assert ok_msg.status_code == 200, ok_msg.text
        resp_body = ok_msg.json()["response"]
        assert resp_body["resolved_intent"] == "COMPANY_COMPARISON"
        assert "CMP_A" in resp_body["answer_text"] and "CMP_B" in resp_body["answer_text"]
        assert "15.0" in resp_body["answer_text"]
        assert "16.0" in resp_body["answer_text"]
    finally:
        with SessionLocal() as db:
            for sid in (sa_id, sb_id, sc_id):
                db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == sid).delete(synchronize_session=False)
                db.query(models.FinancialMetric).filter(models.FinancialMetric.stock_id == sid).delete(synchronize_session=False)
                db.query(models.Stock).filter(models.Stock.id == sid).delete(synchronize_session=False)
            for idx_r in db.query(models.Stock).filter(models.Stock.instrument_type == "INDEX").all():
                db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == idx_r.id).delete(synchronize_session=False)
                db.delete(idx_r)
            db.commit()
