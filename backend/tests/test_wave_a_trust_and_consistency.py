"""Phase 2 Wave A Regression Tests against isolated stock_analyst_test database.

Covers:
  - XAG-01: Agent-specific input freshness validation, period isolation, concurrency, historical snapshots, cross-user isolation
  - XAG-02: Risk cross-agent snapshot consistency without duplicate child AgentResult writes
  - RISK-01: Deterministic risk_score / risk_level / overall_recommendation enforcement & narrative consistency validation
  - NEWS-01 / NEWS-04: Ingestion & query-time news deduplication, concurrency safety, 4-level article counts, and ResearchPersistenceService metrics
  - UI-01: /api/v1/news/{stock_id} schema fields (headline, excerpt, source_type, source_category) and accurate filtering
"""

import datetime
from concurrent.futures import ThreadPoolExecutor
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.db.session import SessionLocal
from backend.app.db import models
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.news_collector import NewsCollector
from backend.app.services.agents.fundamental_agent import fundamental_agent
from backend.app.services.agents.technical_agent import technical_agent
from backend.app.services.agents.news_agent import news_sentiment_agent
from backend.app.services.agents.risk_agent import risk_agent, RISK_SCORE_DISCLOSURE
from backend.app.services.research_persistence_service import research_persistence_service


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _get_test_user_id(db, email: str = "analyst@test.local") -> int:
    user = db.query(models.User).filter(models.User.email == email).first()
    assert user is not None, f"Seeded test user {email} missing in stock_analyst_test"
    return user.id


def _create_isolated_stock(db, ticker: str, name: str) -> models.Stock:
    now = datetime.datetime.now(datetime.timezone.utc)
    s = models.Stock(
        ticker=ticker,
        name=name,
        exchange="NSE",
        sector="Technology",
        industry="Software",
        currency="INR",
        provider_symbol=f"{ticker}.NS",
        created_at=now,
        updated_at=now,
    )
    db.add(s)
    db.commit()
    db.refresh(s)

    base = datetime.date(2026, 10, 1)
    for i in range(30):
        c = 500.0 + (i * 2.0) + ((i % 3) * 1.5)
        db.add(
            models.MarketPrice(
                stock_id=s.id,
                date=base + datetime.timedelta(days=i),
                open=c - 2.0,
                high=c + 4.0,
                low=c - 3.0,
                close=c,
                adj_close=c,
                volume=100000 + i * 500,
                source="test_wave_a",
                retrieved_at=now,
            )
        )
    for yr, rev, op_inc, ni, eq, assets, debt, ca, cl, eps, bvps in [
        (datetime.date(2026, 3, 31), 50000.0, 9000.0, 6000.0, 30000.0, 60000.0, 10000.0, 20000.0, 10000.0, 25.0, 125.0),
        (datetime.date(2025, 3, 31), 45000.0, 8000.0, 5400.0, 27000.0, 55000.0, 9000.0, 18000.0, 9500.0, 22.0, 112.0),
    ]:
        for k, v in {
            "total_revenue": rev,
            "operating_income": op_inc,
            "net_income": ni,
            "shareholders_equity": eq,
            "total_assets": assets,
            "total_debt": debt,
            "current_assets": ca,
            "current_liabilities": cl,
            "eps": eps,
            "book_value_per_share": bvps,
        }.items():
            db.add(
                models.FinancialMetric(
                    stock_id=s.id,
                    metric_name=k,
                    metric_value=v,
                    currency="INR",
                    unit="standard",
                    period_end=yr,
                    period_type="annual",
                    reporting_basis="consolidated",
                    source_name="test_wave_a",
                    retrieved_at=now,
                    validation_status="VALID",
                )
            )
    db.add(
        models.FinancialNews(
            stock_id=s.id,
            headline=f"{name} expands enterprise cloud engineering operations",
            publisher="Economic Times",
            url=f"https://example.com/{ticker.lower()}/init-1",
            canonical_url=f"https://example.com/{ticker.lower()}/init-1",
            content_hash=NewsCollector.generate_content_hash(
                f"{name} expands enterprise cloud engineering operations", "Economic Times", now
            ),
            story_fingerprint=NewsCollector.generate_story_fingerprint(
                f"{name} expands enterprise cloud engineering operations", now
            ),
            published_at=now - datetime.timedelta(days=1),
            retrieved_at=now,
            source_type="RSS_FEED",
            source_name="Google News India",
            excerpt="Operational expansion update.",
        )
    )
    db.commit()
    return s


# ---------------------------------------------------------------------------
# 1. Cache Freshness & Cross-Agent Consistency (XAG-01 & XAG-02)
# ---------------------------------------------------------------------------

def test_cache_freshness_selective_invalidation_and_period_isolation(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    other_stock = None
    try:
        stock = _create_isolated_stock(db, "WAVEA1", "WaveA One Limited")
        other_stock = _create_isolated_stock(db, "WAVEA2", "WaveA Two Limited")
        uid = _get_test_user_id(db)

        # Cold runs for all 4 agents (1y)
        r_fund_1 = fundamental_agent.analyze(db, stock.id, user_id=uid, session_id="u-1001")
        r_tech_1 = technical_agent.analyze(db, stock.id, user_id=uid, session_id="u-1001", analysis_period="1y")
        r_news_1 = news_sentiment_agent.analyze(db, stock.id, user_id=uid, session_id="u-1001")
        r_risk_1 = risk_agent.analyze(db, stock.id, user_id=uid, session_id="u-1001", analysis_period="1y")

        assert r_fund_1["is_persisted_result"] is False
        assert r_tech_1["is_persisted_result"] is False
        assert r_news_1["is_persisted_result"] is False
        assert r_risk_1["is_persisted_result"] is False

        # Unchanged inputs -> valid cache reused across all 4
        assert fundamental_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True
        assert technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True
        assert news_sentiment_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True
        assert risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True

        # Unchanged re-ingestion (bumping retrieved_at on an older metric/price with identical values) must NOT invalidate
        old_metric = db.query(models.FinancialMetric).filter(models.FinancialMetric.stock_id == stock.id).first()
        old_metric.retrieved_at = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=5)
        db.commit()
        assert fundamental_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True

        # Unrelated stock update (WAVEA2) must NOT invalidate WAVEA1
        other_price = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == other_stock.id)
            .order_by(models.MarketPrice.date.desc())
            .first()
        )
        other_price.close = float(other_price.close) + 100.0
        db.commit()
        assert technical_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True

        # Different analysis_period ('1mo' vs '1y') cannot share cache
        r_tech_1mo = technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1mo")
        assert r_tech_1mo["is_persisted_result"] is False
        assert r_tech_1mo["analysis_period"] == "1mo"
        assert technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True

        # 1) New market price invalidates Technical, Fundamental valuation (new latest close), & Risk, NOT News
        now = datetime.datetime.now(datetime.timezone.utc)
        db.add(
            models.MarketPrice(
                stock_id=stock.id,
                date=datetime.date(2026, 11, 1),
                open=640.0,
                high=660.0,
                low=635.0,
                close=650.0,
                adj_close=650.0,
                volume=2000000,
                source="test_wave_a",
                retrieved_at=now,
            )
        )
        db.commit()

        r_tech_2 = technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")
        r_fund_2 = fundamental_agent.analyze(db, stock.id, user_id=uid)
        r_risk_2 = risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")
        r_news_still_cached = news_sentiment_agent.analyze(db, stock.id, user_id=uid)
        assert r_tech_2["is_persisted_result"] is False
        assert r_tech_2["latest_indicators"]["close"] == 650.0
        assert r_fund_2["is_persisted_result"] is False
        assert r_fund_2["stock"]["current_price"] == 650.0
        assert r_risk_2["is_persisted_result"] is False
        assert r_news_still_cached["is_persisted_result"] is True

        # 2) New financial metric invalidates Fundamental & Risk, NOT Technical or News
        eps_row = (
            db.query(models.FinancialMetric)
            .filter(
                models.FinancialMetric.stock_id == stock.id,
                models.FinancialMetric.metric_name == "eps",
                models.FinancialMetric.period_end == datetime.date(2026, 3, 31),
            )
            .first()
        )
        eps_row.metric_value = 32.5
        db.commit()

        assert fundamental_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is False
        assert risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is False
        assert technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True
        assert news_sentiment_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True

        # 3) Ineligible SOCIAL_MEDIA news must NOT invalidate Sentiment or Risk
        db.add(
            models.FinancialNews(
                stock_id=stock.id,
                headline="Random social chatter post",
                publisher="Facebook",
                url="https://facebook.com/post/1",
                canonical_url="https://facebook.com/post/1",
                content_hash=NewsCollector.generate_content_hash("Random social chatter post", "Facebook", now),
                story_fingerprint=NewsCollector.generate_story_fingerprint("Random social chatter post", now),
                published_at=now,
                retrieved_at=now,
                source_type="RSS_FEED",
                source_name="Google News India",
                excerpt="Social noise.",
            )
        )
        db.commit()
        assert news_sentiment_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True
        assert risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True

        # 4) Eligible news invalidates Sentiment & Risk, NOT Fundamental or Technical
        db.add(
            models.FinancialNews(
                stock_id=stock.id,
                headline="WaveA One wins Rs 1200 crore order and dividend approval",
                publisher="Reuters",
                url="https://reuters.com/wavea1-order",
                canonical_url="https://reuters.com/wavea1-order",
                content_hash=NewsCollector.generate_content_hash("WaveA One wins Rs 1200 crore order and dividend approval", "Reuters", now),
                story_fingerprint=NewsCollector.generate_story_fingerprint("WaveA One wins Rs 1200 crore order and dividend approval", now),
                published_at=now,
                retrieved_at=now,
                source_type="RSS_FEED",
                source_name="Google News India",
                excerpt="Major order win.",
            )
        )
        db.commit()
        assert news_sentiment_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is False
        assert risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is False
        assert fundamental_agent.analyze(db, stock.id, user_id=uid)["is_persisted_result"] is True
        assert technical_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")["is_persisted_result"] is True
    finally:
        for obj in (stock, other_stock):
            if obj:
                db.query(models.AgentResult).filter(models.AgentResult.stock_id == obj.id).delete()
                db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == obj.id).delete()
                db.delete(obj)
                db.commit()
        db.close()


def test_concurrent_execution_no_duplicate_agent_results_and_failed_recompute(monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVECON", "Wave Concurrent Ltd")
        uid = _get_test_user_id(db)

        def _worker():
            s = SessionLocal()
            try:
                return technical_agent.analyze(s, stock.id, user_id=uid, session_id="u-1002", analysis_period="1y")
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: _worker(), range(4)))

        assert len(results) == 4
        # Only ONE fresh execution created; remaining threads received persisted cache cleanly
        fresh_count = sum(1 for r in results if not r["is_persisted_result"])
        assert fresh_count == 1
        persisted_count = (
            db.query(models.AgentResult)
            .filter(models.AgentResult.stock_id == stock.id, models.AgentResult.agent_name == "TECHNICAL")
            .count()
        )
        assert persisted_count == 1

        # Failed recomputation (force_refresh=True) must raise and NEVER return stale cached result
        def _boom(*args, **kwargs):
            raise RuntimeError("Simulated indicator explosion")

        monkeypatch.setattr(technical_agent, "compute_deterministic_snapshot", _boom)
        with pytest.raises(RuntimeError, match="Simulated indicator explosion"):
            technical_agent.analyze(db, stock.id, user_id=uid, force_refresh=True)
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_historical_snapshots_immutable_and_cross_user_isolation(auth_client, admin_client, monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVEHIS", "Wave History Ltd")

        # Analyst runs technical analysis at initial price (close=560)
        r1 = auth_client.get(f"/api/v1/agents/technical/{stock.id}")
        assert r1.status_code == 200
        old_close = r1.json()["latest_indicators"]["close"]

        hist_list = auth_client.get(f"/api/v1/agents/history?stock_id={stock.id}").json()
        assert hist_list["total_count"] >= 1
        first_result_id = hist_list["items"][0]["id"]

        # Admin user cannot read Analyst's current cache cleanly via their own user-scoped endpoint (cold for admin)
        r_admin = admin_client.get(f"/api/v1/agents/technical/{stock.id}")
        assert r_admin.status_code == 200
        assert r_admin.json()["is_persisted_result"] is False

        # Verify another regular non-admin user gets 403 on Analyst's history snapshot
        other_c = TestClient(app, headers={"Origin": "http://testserver"})
        reg = other_c.post(
            "/api/v1/auth/register",
            json={
                "full_name": "Peer User",
                "email": "peer_wave_a@test.local",
                "password": "PeerStrongPassword2026!",
                "confirm_password": "PeerStrongPassword2026!",
                "accepted_terms": True,
            },
        )
        assert reg.status_code in (200, 201, 409)
        login = other_c.post(
            "/api/v1/auth/login",
            json={"email": "peer_wave_a@test.local", "password": "PeerStrongPassword2026!"},
        )
        assert login.status_code == 200
        assert other_c.get(f"/api/v1/agents/history/{first_result_id}").status_code == 403

        # Add newer market price -> live endpoint recomputes, while historical snapshot keeps old_close!
        now = datetime.datetime.now(datetime.timezone.utc)
        db.add(
            models.MarketPrice(
                stock_id=stock.id,
                date=datetime.date(2026, 11, 2),
                open=700.0,
                high=720.0,
                low=695.0,
                close=715.0,
                adj_close=715.0,
                volume=1500000,
                source="test_wave_a",
                retrieved_at=now,
            )
        )
        db.commit()

        r2 = auth_client.get(f"/api/v1/agents/technical/{stock.id}")
        assert r2.status_code == 200
        assert r2.json()["is_persisted_result"] is False
        assert r2.json()["latest_indicators"]["close"] == 715.0

        snap_old = auth_client.get(f"/api/v1/agents/history/{first_result_id}")
        assert snap_old.status_code == 200
        assert snap_old.json()["is_historical_snapshot"] is True
        assert snap_old.json()["latest_indicators"]["close"] == old_close
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_risk_score_determinism_boundaries_and_no_child_writes(monkeypatch):
    # Boundary checks for consistent mapping
    assert risk_agent.map_risk_classification(10) == ("LOW", "LOW_RISK")
    assert risk_agent.map_risk_classification(34) == ("LOW", "LOW_RISK")
    assert risk_agent.map_risk_classification(35) == ("MODERATE", "MONITOR")
    assert risk_agent.map_risk_classification(59) == ("MODERATE", "MONITOR")
    assert risk_agent.map_risk_classification(60) == ("ELEVATED", "HIGH_CAUTION")
    assert risk_agent.map_risk_classification(74) == ("ELEVATED", "HIGH_CAUTION")
    assert risk_agent.map_risk_classification(75) == ("HIGH", "HIGH_CAUTION")
    assert risk_agent.map_risk_classification(95) == ("HIGH", "HIGH_CAUTION")

    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVERISK", "Wave Risk Corp")
        uid = _get_test_user_id(db)

        # 1) Offline fallback mode
        _disable_gemini(monkeypatch)
        fb_1 = risk_agent.analyze(db, stock.id, user_id=uid, force_refresh=True)
        fb_2 = risk_agent.analyze(db, stock.id, user_id=uid, force_refresh=True)
        assert fb_1["risk_report"]["risk_score"] == fb_2["risk_report"]["risk_score"]
        assert fb_1["risk_report"]["risk_level"] == fb_2["risk_report"]["risk_level"]
        assert fb_1["risk_report"]["overall_recommendation"] == fb_2["risk_report"]["overall_recommendation"]
        assert RISK_SCORE_DISCLOSURE in fb_1["risk_report"]["limitations"]

        # Verify ZERO unintended child AgentResult rows were persisted for peer agents (XAG-02)
        child_cnt = (
            db.query(models.AgentResult)
            .filter(
                models.AgentResult.stock_id == stock.id,
                models.AgentResult.agent_name.in_(["FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT"]),
            )
            .count()
        )
        assert child_cnt == 0

        expected_score = fb_1["risk_report"]["risk_score"]
        expected_level = fb_1["risk_report"]["risk_level"]
        expected_rec = fb_1["risk_report"]["overall_recommendation"]
        ann_vol = fb_1["quantitative_risk"]["annualized_volatility_pct"]
        mdd = fb_1["quantitative_risk"]["max_drawdown_pct"]
        var95 = fb_1["quantitative_risk"]["var_95_daily_pct"]

        # 2) Mock Gemini returning contradictory JSON risk_score/level but valid narrative -> Python overwrites JSON fields
        def _mock_consistent_prose_wrong_score(prompt, system_instruction, fallback_data):
            return {
                "summary": (
                    f"Wave Risk Corp exhibits historical annualized volatility of {ann_vol}%, "
                    f"maximum drawdown of {mdd}%, and daily 95% VaR of {var95}% under balanced leverage."
                ),
                "key_findings": [
                    f"Annualized volatility is {ann_vol}%.",
                    f"Maximum drawdown is {mdd}%.",
                ],
                "positive_factors": ["Low debt ratio"],
                "concerns": ["Market fluctuations"],
                "limitations": ["Normal VaR assumptions"],
                "source_references": ["NSE OHLCV"],
                "risk_score": 92,
                "risk_level": "HIGH",
                "overall_recommendation": "HIGH_CAUTION",
                "ai_available": True,
                "model_name": "mock-gemini",
                "analysis_mode": "GEMINI_INTERPRETATION",
            }

        monkeypatch.setattr(gemini_service, "generate_json_interpretation", _mock_consistent_prose_wrong_score)
        res_ai = risk_agent.analyze(db, stock.id, user_id=uid, force_refresh=True)
        assert res_ai["quantitative_risk"] == fb_1["quantitative_risk"]
        assert res_ai["risk_report"]["risk_score"] == expected_score
        assert res_ai["risk_report"]["risk_level"] == expected_level
        assert res_ai["risk_report"]["overall_recommendation"] == expected_rec
        assert RISK_SCORE_DISCLOSURE in res_ai["risk_report"]["limitations"]

        # 3) Mock Gemini returning contradictory narrative / unsupported numbers -> rejected to safe fallback
        def _mock_contradictory_narrative(prompt, system_instruction, fallback_data):
            return {
                "summary": "This stock carries an extreme high risk profile (score: 91/100) with annualized volatility of 84.5%.",
                "key_findings": ["Risk score is 91/100 due to extreme turbulence."],
                "risk_score": 91,
                "risk_level": "HIGH",
                "overall_recommendation": "HIGH_CAUTION",
                "ai_available": True,
                "model_name": "mock-gemini",
                "analysis_mode": "GEMINI_INTERPRETATION",
            }

        monkeypatch.setattr(gemini_service, "generate_json_interpretation", _mock_contradictory_narrative)
        res_rejected = risk_agent.analyze(db, stock.id, user_id=uid, force_refresh=True)
        assert res_rejected["risk_report"]["ai_available"] is False
        assert res_rejected["risk_report"]["analysis_mode"] == "DETERMINISTIC_FALLBACK"
        assert res_rejected["risk_report"]["risk_score"] == expected_score
        assert res_rejected["risk_report"]["risk_level"] == expected_level
        assert res_rejected["risk_report"]["overall_recommendation"] == expected_rec
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_news_dedup_ingestion_concurrency_and_similar_distinct_stories(monkeypatch):
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVENEWS", "Wave News Limited")
        now = datetime.datetime.now(datetime.timezone.utc)
        collector = NewsCollector()

        # Mock RSS + YFinance to emit duplicates across renamed publishers & tracking URLs, plus distinct Q1 vs Q2
        sample_candidates = [
            {
                "headline": "Wave News Q2 profit rises 18% on margin expansion",
                "publisher": "Investment Guru India",
                "url": "https://example.com/news/q2-profit?oc=5&utm_source=rss",
                "canonical_url": collector.normalize_url("https://example.com/news/q2-profit?oc=5&utm_source=rss"),
                "content_hash": collector.generate_content_hash("Wave News Q2 profit rises 18% on margin expansion", "Investment Guru India", now),
                "story_fingerprint": collector.generate_story_fingerprint("Wave News Q2 profit rises 18% on margin expansion", now),
                "published_at": now,
                "retrieved_at": now,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Strong Q2 profitability.",
            },
            # Changed publisher + changed URL query param -> MUST BE SKIPPED!
            {
                "headline": "Wave News Q2 profit rises 18% on margin expansion",
                "publisher": "Investment Guru",
                "url": "https://example.com/news/q2-profit?utm_medium=web",
                "canonical_url": collector.normalize_url("https://example.com/news/q2-profit?utm_medium=web"),
                "content_hash": collector.generate_content_hash("Wave News Q2 profit rises 18% on margin expansion", "Investment Guru", now),
                "story_fingerprint": collector.generate_story_fingerprint("Wave News Q2 profit rises 18% on margin expansion", now),
                "published_at": now,
                "retrieved_at": now,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Strong Q2 profitability.",
            },
            # Identical canonical URL, slightly edited headline -> MUST BE SKIPPED!
            {
                "headline": "UPDATE: Wave News Q2 profit rises 18% on margin expansion today",
                "publisher": "Mint",
                "url": "https://example.com/news/q2-profit",
                "canonical_url": collector.normalize_url("https://example.com/news/q2-profit"),
                "content_hash": collector.generate_content_hash("UPDATE: Wave News Q2 profit rises 18% on margin expansion today", "Mint", now),
                "story_fingerprint": collector.generate_story_fingerprint("UPDATE: Wave News Q2 profit rises 18% on margin expansion today", now),
                "published_at": now,
                "retrieved_at": now,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Edited headline copy.",
            },
            # Distinct corporate event (Q1 vs Q2) with similar headline -> MUST NOT BE MERGED!
            {
                "headline": "Wave News Q1 profit rises 11% on margin expansion",
                "publisher": "Reuters",
                "url": "https://example.com/news/q1-profit",
                "canonical_url": collector.normalize_url("https://example.com/news/q1-profit"),
                "content_hash": collector.generate_content_hash("Wave News Q1 profit rises 11% on margin expansion", "Reuters", now),
                "story_fingerprint": collector.generate_story_fingerprint("Wave News Q1 profit rises 11% on margin expansion", now),
                "published_at": now - datetime.timedelta(days=2),
                "retrieved_at": now,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Prior quarter report.",
            },
        ]

        monkeypatch.setattr(collector, "fetch_google_news_rss", lambda _s: sample_candidates)
        monkeypatch.setattr(collector, "fetch_yfinance_news", lambda _s: [])

        stock_id = stock.id

        # Run 3 concurrent ingestions on separate sessions
        def _ingest():
            s = SessionLocal()
            try:
                st = s.query(models.Stock).filter(models.Stock.id == stock_id).first()
                return collector.collect_and_store(s, st)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=3) as pool:
            ingest_results = list(pool.map(lambda _: _ingest(), range(3)))

        # Exactly 2 new distinct articles inserted (+ 1 initial seeded article = 3 total)
        assert sum(r["records_ingested"] for r in ingest_results) == 2
        total_db_news = db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == stock.id).count()
        assert total_db_news == 3
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()


def test_historical_news_dedup_query_counts_persistence_and_api_filters(auth_client, monkeypatch):
    _disable_gemini(monkeypatch)
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVENQ", "Wave News Query Ltd")
        now = datetime.datetime.now(datetime.timezone.utc)

        # Insert a legacy-style duplicate (different content_hash, NULL story_fingerprint, identical headline & URL)
        db.add(
            models.FinancialNews(
                stock_id=stock.id,
                headline="Wave News Query Ltd expands enterprise cloud engineering operations",
                publisher="Legacy Syndicate",
                url="https://example.com/wavenq/init-1?oc=5",
                canonical_url="https://example.com/wavenq/init-1?oc=5",
                content_hash="legacy_diff_hash_1",
                story_fingerprint=None,
                published_at=now - datetime.timedelta(days=2),
                retrieved_at=now,
                source_type="RSS_FEED",
                source_name="Google News India",
                excerpt="Duplicate legacy copy.",
            )
        )
        # Plus 1 social media record (unique story, but ineligible)
        db.add(
            models.FinancialNews(
                stock_id=stock.id,
                headline="Social buzz on Wave News Query",
                publisher="Facebook",
                url="https://facebook.com/wavenq-buzz",
                canonical_url="https://facebook.com/wavenq-buzz",
                content_hash="legacy_fb_hash",
                story_fingerprint=None,
                published_at=now - datetime.timedelta(hours=6),
                retrieved_at=now,
                source_type="RSS_FEED",
                source_name="Google News India",
                excerpt="Social buzz.",
            )
        )
        # Plus 1 genuinely distinct market commentary article
        db.add(
            models.FinancialNews(
                stock_id=stock.id,
                headline="Wave News Query signs new banking partner contract",
                publisher="Univest",
                url="https://example.com/wavenq/partner-contract",
                canonical_url="https://example.com/wavenq/partner-contract",
                content_hash="distinct_partner_hash",
                story_fingerprint=NewsCollector.generate_story_fingerprint("Wave News Query signs new banking partner contract", now),
                published_at=now - datetime.timedelta(hours=2),
                retrieved_at=now,
                source_type="RSS_FEED",
                source_name="Google News India",
                excerpt="New contract win.",
            )
        )
        db.commit()

        # Run News Sentiment API endpoint
        resp = auth_client.get(f"/api/v1/agents/news-sentiment/{stock.id}")
        assert resp.status_code == 200
        payload = resp.json()

        # Raw = 4, Unique = 3 (legacy duplicate collapsed), Eligible = 2 (Facebook excluded), Analyzed = 2 (< 15, never padded)
        assert payload["total_collected_articles"] == 4
        assert payload["unique_collected_articles"] == 3
        assert payload["eligible_articles_count"] == 2
        assert payload["analyzed_articles_count"] == 2
        assert len(payload["articles"]) == 2

        # Verify ResearchPersistenceService stored accurate calculated_metrics (NEWS-04)
        latest_ar = (
            db.query(models.AgentResult)
            .filter(models.AgentResult.stock_id == stock.id, models.AgentResult.agent_name == "NEWS_SENTIMENT")
            .order_by(models.AgentResult.id.desc())
            .first()
        )
        assert latest_ar is not None
        cm = latest_ar.calculated_metrics
        assert cm["total_collected_articles"] == 4
        assert cm["unique_collected_articles"] == 3
        assert cm["eligible_articles_count"] == 2
        assert cm["analyzed_articles_count"] == 2
        assert cm["sentiment_score"] == payload["sentiment_analysis"]["sentiment_score"]

        # Verify /api/v1/news/{stock_id} returns exact schema fields and accurate filters (UI-01)
        res_all = auth_client.get(f"/api/v1/news/{stock.id}?auto_fetch=false")
        assert res_all.status_code == 200
        news_all = res_all.json()["news"]
        assert len(news_all) == 3  # 3 unique stories
        assert all("headline" in item and item["headline"] for item in news_all)
        assert all("source_category" in item and item["source_category"] for item in news_all)

        # RSS item published by "Univest" must be classified MARKET_COMMENTARY, NOT FINANCIAL_JOURNALISM
        res_journ = auth_client.get(f"/api/v1/news/{stock.id}?auto_fetch=false&source_category=FINANCIAL_JOURNALISM")
        assert res_journ.status_code == 200
        assert len(res_journ.json()["news"]) == 1
        assert res_journ.json()["news"][0]["publisher"] == "Economic Times"

        res_comm = auth_client.get(f"/api/v1/news/{stock.id}?auto_fetch=false&source_category=MARKET_COMMENTARY")
        assert res_comm.status_code == 200
        assert len(res_comm.json()["news"]) == 1
        assert res_comm.json()["news"][0]["publisher"] == "Univest"

        res_empty = auth_client.get(f"/api/v1/news/{stock.id}?auto_fetch=false&source_category=CORPORATE_ANNOUNCEMENT")
        assert res_empty.status_code == 200
        assert res_empty.json()["news"] == []
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


# ---------------------------------------------------------------------------
# 4. Final Acceptance Hardening Tests (Items 1, 2, 3, 4)
# ---------------------------------------------------------------------------

def test_peer_signal_consistency_across_cold_ai_warm_fallback_and_force_refresh(monkeypatch):
    """Item 1: Peer verdicts, divergences, and Risk score must stay identical across cold/warm AI/fallback/force_refresh."""
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVEPEER", "Wave Peer Consistency Ltd")
        uid = _get_test_user_id(db)

        # Populate warm AI cache with deliberately conflicting Gemini verdicts vs Python deterministic baseline
        def _biased_gemini_json(prompt, system_instruction="", fallback_data=None):
            if fallback_data and "overall_fundamental_verdict" in fallback_data:
                out = dict(fallback_data)
                out.update({"overall_fundamental_verdict": "WEAK", "ai_available": True, "model_name": "gemini-test"})
                return out
            if fallback_data and "overall_technical_bias" in fallback_data:
                out = dict(fallback_data)
                out.update({"overall_technical_bias": "BEARISH", "ai_available": True, "model_name": "gemini-test"})
                return out
            if fallback_data and "overall_sentiment" in fallback_data:
                out = dict(fallback_data)
                out.update({"overall_sentiment": "BEARISH", "sentiment_score": -0.75, "ai_available": True, "model_name": "gemini-test"})
                return out
            return dict(fallback_data or {})

        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))
        monkeypatch.setattr(gemini_service, "generate_json_interpretation", _biased_gemini_json)

        fundamental_agent.analyze(db, stock.id, user_id=uid, session_id="u-peer")
        technical_agent.analyze(db, stock.id, user_id=uid, session_id="u-peer", analysis_period="1y")
        news_sentiment_agent.analyze(db, stock.id, user_id=uid, session_id="u-peer")

        # Even with warm AI cache holding WEAK/BEARISH/BEARISH, get_peer_signal MUST stay deterministic!
        det_fund = fundamental_agent.compute_deterministic_snapshot(db, stock.id)
        peer_fund = fundamental_agent.get_peer_signal(db, stock.id, user_id=uid, analysis_period="1y", force_refresh=False)
        assert peer_fund["interpretation"]["overall_fundamental_verdict"] == det_fund["interpretation"]["overall_fundamental_verdict"]

        # 1) Cold Risk cache (while peers have warm AI cache)
        r_cold = risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")
        assert r_cold["is_persisted_result"] is False

        # 2) Warm Risk cache
        r_warm = risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y")
        assert r_warm["is_persisted_result"] is True

        # 3) force_refresh=True with AI configured
        r_force = risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y", force_refresh=True)
        assert r_force["is_persisted_result"] is False

        # 4) Deterministic fallback mode
        _disable_gemini(monkeypatch)
        r_fallback = risk_agent.analyze(db, stock.id, user_id=uid, analysis_period="1y", force_refresh=True)

        for variant in (r_cold, r_warm, r_force, r_fallback):
            assert variant["quantitative_risk"] == r_cold["quantitative_risk"]
            assert variant["detected_divergences"] == r_cold["detected_divergences"]
            assert variant["risk_report"]["risk_score"] == r_cold["risk_report"]["risk_score"]
            assert variant["risk_report"]["risk_level"] == r_cold["risk_report"]["risk_level"]
            assert variant["risk_report"]["overall_recommendation"] == r_cold["risk_report"]["overall_recommendation"]
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_input_snapshot_atomicity_under_concurrent_ingestion(monkeypatch):
    """Item 2: Concurrent ingestion mid-analysis must NOT skew persisted input_version vs calculated prices."""
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVEATOM", "Wave Atomicity Ltd")
        stock_id = stock.id
        uid = _get_test_user_id(db)
        pre_ver, _ = research_persistence_service.compute_input_snapshot(db, stock_id, "TECHNICAL", "1y")
        latest_before = (
            db.query(models.MarketPrice)
            .filter(models.MarketPrice.stock_id == stock_id)
            .order_by(models.MarketPrice.date.desc(), models.MarketPrice.id.desc())
            .first()
        )
        expected_before_close = round(float(latest_before.close), 2)
        next_date = latest_before.date + datetime.timedelta(days=1)

        injected = {"done": False}

        def _concurrent_ingest_during_gemini(prompt, system_instruction="", fallback_data=None):
            if not injected["done"]:
                injected["done"] = True
                # Verify outer session holds no active/idle PostgreSQL transaction during Gemini network call
                assert db.in_transaction() is False
                # Simulate another ingestion worker committing a new closing price while Gemini is over HTTP
                w_db = SessionLocal()
                try:
                    w_db.add(models.MarketPrice(
                        stock_id=stock_id,
                        date=next_date,
                        open=9980.0,
                        high=10010.0,
                        low=9975.0,
                        close=9999.0,
                        adj_close=9999.0,
                        volume=500000,
                        source="concurrent_ingest",
                        retrieved_at=datetime.datetime.now(datetime.timezone.utc),
                    ))
                    w_db.commit()
                finally:
                    w_db.close()
            out = dict(fallback_data or {})
            out.update({"ai_available": True, "model_name": "gemini-test"})
            return out

        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))
        monkeypatch.setattr(gemini_service, "generate_json_interpretation", _concurrent_ingest_during_gemini)

        res_first = technical_agent.analyze(db, stock_id, user_id=uid, session_id="u-atom", analysis_period="1y")
        assert injected["done"] is True
        # Output price and persisted input_version MUST both match the pre-ingestion atomic bundle!
        assert res_first["input_version"] == pre_ver
        assert res_first["stock"]["current_price"] == expected_before_close
        assert res_first["latest_indicators"]["close"] == expected_before_close

        # Subsequent call sees newly committed 9999.0 session -> auto-invalidates and recomputes cleanly!
        res_second = technical_agent.analyze(db, stock_id, user_id=uid, session_id="u-atom", analysis_period="1y")
        assert res_second["is_persisted_result"] is False
        assert res_second["input_version"] != pre_ver
        assert res_second["stock"]["current_price"] == 9999.0
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_conservative_news_dedup_quarters_undated_and_concurrent_same_url_diff_headline(auth_client, monkeypatch):
    """Item 3: Different quarters & undated gaps stay distinct; same URL diff-headline concurrent inserts collapse safely."""
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVECONS", "Wave Conservative News Ltd")
        stock_id = stock.id
        collector = NewsCollector()
        now = datetime.datetime.now(datetime.timezone.utc)
        q1_date = now - datetime.timedelta(days=95)
        q2_date = now - datetime.timedelta(days=5)

        candidates = [
            # Identical generic headline in Q1 and Q2 with distinct URLs -> BOTH must survive!
            {
                "headline": "Wave Conservative News Ltd Quarterly Financial Results Notice",
                "publisher": "Economic Times",
                "url": "https://example.com/wavecons/q1-notice",
                "canonical_url": collector.normalize_url("https://example.com/wavecons/q1-notice"),
                "content_hash": collector.generate_content_hash("Wave Conservative News Ltd Quarterly Financial Results Notice", "Economic Times", q1_date),
                "story_fingerprint": collector.generate_story_fingerprint("Wave Conservative News Ltd Quarterly Financial Results Notice", q1_date),
                "published_at": q1_date,
                "retrieved_at": q1_date,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Q1 filing.",
            },
            {
                "headline": "Wave Conservative News Ltd Quarterly Financial Results Notice",
                "publisher": "Economic Times",
                "url": "https://example.com/wavecons/q2-notice",
                "canonical_url": collector.normalize_url("https://example.com/wavecons/q2-notice"),
                "content_hash": collector.generate_content_hash("Wave Conservative News Ltd Quarterly Financial Results Notice", "Economic Times", q2_date),
                "story_fingerprint": collector.generate_story_fingerprint("Wave Conservative News Ltd Quarterly Financial Results Notice", q2_date),
                "published_at": q2_date,
                "retrieved_at": q2_date,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Q2 filing.",
            },
            # Missing publication dates in two separate quarters (> 7d retrieved_at apart) -> BOTH survive!
            {
                "headline": "Board Meeting Intimation Archive",
                "publisher": "Mint",
                "url": "https://example.com/wavecons/undated-q1",
                "canonical_url": collector.normalize_url("https://example.com/wavecons/undated-q1"),
                "content_hash": collector.generate_content_hash("Board Meeting Intimation Archive", "Mint", q1_date),
                "story_fingerprint": collector.generate_story_fingerprint("Board Meeting Intimation Archive", None, fallback_dt=q1_date),
                "published_at": None,
                "retrieved_at": q1_date,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Undated Q1 archive.",
            },
            {
                "headline": "Board Meeting Intimation Archive",
                "publisher": "Mint",
                "url": "https://example.com/wavecons/undated-q2",
                "canonical_url": collector.normalize_url("https://example.com/wavecons/undated-q2"),
                "content_hash": collector.generate_content_hash("Board Meeting Intimation Archive", "Mint", q2_date),
                "story_fingerprint": collector.generate_story_fingerprint("Board Meeting Intimation Archive", None, fallback_dt=q2_date),
                "published_at": None,
                "retrieved_at": q2_date,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Undated Q2 archive.",
            },
            # Undated duplicate on same day (same retrieved_at, different URL) -> 2nd collapses!
            {
                "headline": "Board Meeting Intimation Archive",
                "publisher": "Business Standard",
                "url": "https://example.com/wavecons/undated-q2-dup",
                "canonical_url": collector.normalize_url("https://example.com/wavecons/undated-q2-dup"),
                "content_hash": collector.generate_content_hash("Board Meeting Intimation Archive", "Business Standard", q2_date) + "_same_day_dup",
                "story_fingerprint": collector.generate_story_fingerprint("Board Meeting Intimation Archive", None, fallback_dt=q2_date),
                "published_at": None,
                "retrieved_at": q2_date,
                "source_type": "RSS_FEED",
                "source_name": "Google News India",
                "excerpt": "Undated same-day duplicate.",
            },
        ]

        monkeypatch.setattr(collector, "fetch_google_news_rss", lambda _s: candidates)
        monkeypatch.setattr(collector, "fetch_yfinance_news", lambda _s: [])
        ingest_summary = collector.collect_and_store(db, stock)
        assert ingest_summary["records_ingested"] == 4

        # API /api/v1/news/{stock_id} must preserve all 4 distinct items + 1 initial item = 5
        res = auth_client.get(f"/api/v1/news/{stock_id}?auto_fetch=false")
        assert res.status_code == 200
        assert res.json()["total_count"] == 5

        # Now simulate concurrent ingestion of the SAME normalized URL with TWO DIFFERENT headline fingerprints!
        shared_url = "https://example.com/wavecons/shared-concurrent-article?utm_source=rss"
        worker_payloads = [
            [
                {
                    "headline": "Wave Conservative Headline Variant Alpha",
                    "publisher": "Reuters",
                    "url": shared_url,
                    "canonical_url": collector.normalize_url(shared_url),
                    "content_hash": collector.generate_content_hash("Wave Conservative Headline Variant Alpha", "Reuters", now),
                    "story_fingerprint": collector.generate_story_fingerprint("Wave Conservative Headline Variant Alpha", now),
                    "published_at": now,
                    "retrieved_at": now,
                    "source_type": "RSS_FEED",
                    "source_name": "Google News India",
                    "excerpt": "Variant Alpha",
                }
            ],
            [
                {
                    "headline": "Wave Conservative Headline Variant Beta Completely Renamed",
                    "publisher": "Bloomberg",
                    "url": "https://example.com/wavecons/shared-concurrent-article?oc=5",
                    "canonical_url": collector.normalize_url("https://example.com/wavecons/shared-concurrent-article?oc=5"),
                    "content_hash": collector.generate_content_hash("Wave Conservative Headline Variant Beta Completely Renamed", "Bloomberg", now),
                    "story_fingerprint": collector.generate_story_fingerprint("Wave Conservative Headline Variant Beta Completely Renamed", now),
                    "published_at": now,
                    "retrieved_at": now,
                    "source_type": "RSS_FEED",
                    "source_name": "Google News India",
                    "excerpt": "Variant Beta",
                }
            ],
        ]

        def _concurrent_ingest(idx: int):
            c = NewsCollector()
            c.fetch_google_news_rss = lambda _s, items=worker_payloads[idx]: items
            c.fetch_yfinance_news = lambda _s: []
            s = SessionLocal()
            try:
                st = s.query(models.Stock).filter(models.Stock.id == stock_id).first()
                return c.collect_and_store(s, st)
            finally:
                s.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            conc_res = list(pool.map(_concurrent_ingest, [0, 1]))

        assert sum(r["records_ingested"] for r in conc_res) == 1
        assert db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == stock_id).count() == 6
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()


def test_news_cache_metadata_consistency_live_vs_historical_snapshot(auth_client, monkeypatch):
    """Item 4: Adding excluded social media / duplicate news updates live collection stats without re-running Gemini or altering history."""
    db = SessionLocal()
    stock = None
    try:
        stock = _create_isolated_stock(db, "WAVEMETA", "Wave Metadata Ltd")
        uid = _get_test_user_id(db)
        now = datetime.datetime.now(datetime.timezone.utc)

        gemini_calls = {"count": 0}

        def _counting_gemini(prompt, system_instruction="", fallback_data=None):
            gemini_calls["count"] += 1
            out = dict(fallback_data or {})
            out.update({"ai_available": True, "model_name": "gemini-test"})
            return out

        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))
        monkeypatch.setattr(gemini_service, "generate_json_interpretation", _counting_gemini)

        first = news_sentiment_agent.analyze(db, stock.id, user_id=uid, session_id="u-meta")
        assert first["is_persisted_result"] is False
        assert gemini_calls["count"] == 1
        assert first["total_collected_articles"] == 1
        assert first["unique_collected_articles"] == 1
        assert first["eligible_articles_count"] == 1
        assert first["analyzed_articles_count"] == 1

        ar_row = (
            db.query(models.AgentResult)
            .filter(models.AgentResult.stock_id == stock.id, models.AgentResult.agent_name == "NEWS_SENTIMENT")
            .order_by(models.AgentResult.id.desc())
            .first()
        )
        hist_id = ar_row.id

        # Add 1 excluded social media article + 1 duplicate of existing headline (neither alters eligible batch!)
        db.add(models.FinancialNews(
            stock_id=stock.id,
            headline="Facebook chatter on Wave Metadata Ltd",
            publisher="Facebook",
            url="https://facebook.com/wavemeta",
            canonical_url="https://facebook.com/wavemeta",
            content_hash="fb_wavemeta_1",
            story_fingerprint=NewsCollector.generate_story_fingerprint("Facebook chatter on Wave Metadata Ltd", now),
            published_at=now - datetime.timedelta(hours=2),
            retrieved_at=now,
            source_type="RSS_FEED",
            source_name="Google News India",
            excerpt="Social post",
        ))
        db.add(models.FinancialNews(
            stock_id=stock.id,
            headline="Wave Metadata Ltd expands enterprise cloud engineering operations",
            publisher="Syndicated Mirror",
            url=f"https://example.com/wavemeta/init-1?utm_medium=mirror",
            canonical_url="https://example.com/wavemeta/init-1",
            content_hash="dup_wavemeta_mirror",
            story_fingerprint=None,
            published_at=now - datetime.timedelta(days=2),
            retrieved_at=now,
            source_type="RSS_FEED",
            source_name="Google News India",
            excerpt="Mirror dup.",
        ))
        db.commit()

        # Re-query live News Sentiment: cache HIT (zero extra Gemini calls!) + refreshed live stats!
        second = news_sentiment_agent.analyze(db, stock.id, user_id=uid, session_id="u-meta")
        assert second["is_persisted_result"] is True
        assert gemini_calls["count"] == 1  # ZERO unnecessary Gemini call!
        assert second["total_collected_articles"] == 3
        assert second["unique_collected_articles"] == 2
        assert second["eligible_articles_count"] == 1
        assert second["excluded_social_articles_count"] == 1
        assert second["duplicate_articles_collapsed"] == 1
        assert second["live_collection_stats"]["total_collected_articles"] == 3
        assert second["historical_snapshot_stats"]["total_collected_articles"] == 1

        # Immutable historical research endpoint preserves original 1 / 1 / 1 statistics!
        hist_resp = auth_client.get(f"/api/v1/agents/history/{hist_id}")
        assert hist_resp.status_code == 200
        hist_json = hist_resp.json()
        assert hist_json["is_historical_snapshot"] is True
        assert hist_json["total_collected_articles"] == 1
        assert hist_json["unique_collected_articles"] == 1
        assert hist_json["eligible_articles_count"] == 1
    finally:
        if stock:
            db.query(models.AgentResult).filter(models.AgentResult.stock_id == stock.id).delete()
            db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).delete()
            db.delete(stock)
            db.commit()
        db.close()
