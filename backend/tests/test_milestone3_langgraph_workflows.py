"""Milestone 3 LangGraph Supervisor Multi-Agent Workflow Tests (stock_analyst_test)."""

import datetime
from fastapi.testclient import TestClient

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.auth_service import auth_service
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import GeminiService
from backend.app.services.orchestration.graph import COMPILED_RESEARCH_GRAPH
from backend.app.services.orchestration.report_synthesis import (
    ConsolidatedResearchReportSchema,
    detect_cross_agent_conflicts,
)
from backend.app.services.orchestration.supervisor import research_supervisor_service
from backend.app.services.orchestration.workflow_persistence import reconcile_interrupted_workflows
from backend.app.services.agents.technical_agent import technical_agent


def _disable_gemini(monkeypatch):
    monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: False))


def _seed_comprehensive_stock(db, ticker: str, name: str):
    now = datetime.datetime.now(datetime.timezone.utc)
    stock = models.Stock(
        ticker=ticker,
        name=name,
        exchange="NSE",
        sector="Technology",
        currency="INR",
        provider_symbol=f"{ticker}.NS",
        created_at=now,
        updated_at=now,
    )
    db.add(stock)
    db.commit()
    db.refresh(stock)

    # Financials across FY25 and FY26
    fy26 = datetime.date(2026, 3, 31)
    fy25 = datetime.date(2025, 3, 31)
    for k, v in {
        "total_revenue": 1200.0,
        "operating_income": 280.0,
        "net_income": 180.0,
        "gross_profit": 600.0,
        "shareholders_equity": 1000.0,
        "total_assets": 1400.0,
        "total_liabilities": 400.0,
        "total_debt": 100.0,
        "current_assets": 500.0,
        "current_liabilities": 200.0,
        "eps": 20.0,
        "book_value_per_share": 100.0,
    }.items():
        db.add(models.FinancialMetric(
            stock_id=stock.id, metric_name=k, metric_value=v,
            currency="INR", unit="standard", period_end=fy26,
            period_type="annual", reporting_basis="consolidated",
            source_name="nse_filing_verified", retrieved_at=now, validation_status="VALID",
        ))
    for k, v in {
        "total_revenue": 1000.0,
        "net_income": 150.0,
        "shareholders_equity": 900.0,
        "total_assets": 1300.0,
    }.items():
        db.add(models.FinancialMetric(
            stock_id=stock.id, metric_name=k, metric_value=v,
            currency="INR", unit="standard", period_end=fy25,
            period_type="annual", reporting_basis="consolidated",
            source_name="nse_filing_verified", retrieved_at=now, validation_status="VALID",
        ))

    # 60 historical prices (weekdays)
    start_d = datetime.date.today() - datetime.timedelta(days=95)
    cur = start_d
    idx = 0
    while idx < 60:
        if cur.weekday() < 5:
            c = round(500.0 + idx * 1.2, 2)
            db.add(models.MarketPrice(
                stock_id=stock.id, date=cur,
                open=c - 2.0, high=c + 4.0, low=c - 3.0, close=c, adj_close=c,
                volume=120000 + idx * 100, source="yfinance_test", retrieved_at=now,
            ))
            idx += 1
        cur += datetime.timedelta(days=1)

    # Recent verified financial news
    for i in range(4):
        db.add(models.FinancialNews(
            stock_id=stock.id,
            headline=f"{name} delivers quarterly profit growth milestone #{i + 1}",
            publisher="Economic Times",
            url=f"https://example.org/{ticker.lower()}-news-{i + 1}",
            canonical_url=f"https://example.org/{ticker.lower()}-news-{i + 1}",
            content_hash=f"{ticker.lower()}-hash-{i + 1}",
            story_fingerprint=f"{ticker.lower()}-fp-{i + 1}",
            published_at=now - datetime.timedelta(days=3 + i),
            retrieved_at=now,
            source_type="RSS",
            source_name="google_news_rss",
            excerpt="Strong enterprise demand lifted quarterly profitability.",
        ))

    db.commit()
    return stock


def test_langgraph_atomic_snapshot_isolation_single_parent_task_and_no_risk_reruns(monkeypatch):
    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    assert hasattr(COMPILED_RESEARCH_GRAPH, "invoke")
    assert set(COMPILED_RESEARCH_GRAPH.nodes.keys()) >= {
        "initialize_workflow",
        "validate_request",
        "prepare_data",
        "capture_shared_snapshot",
        "fundamental_node",
        "technical_node",
        "news_sentiment_node",
        "specialist_join",
        "risk_analysis",
        "conflict_detection",
        "supervisor_synthesis",
        "validate_report",
        "persist_report",
    }

    db = SessionLocal()
    stock = None
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock = _seed_comprehensive_stock(db, "M3ATOM", "Milestone3 Atomic Corp")

        # Simulate concurrent scheduler news/price ingestion firing while specialist node runs
        orig_tech_analyze = technical_agent.analyze
        injected = {"done": False}

        def _spy_and_concurrent_ingest(sess, sid, **kwargs):
            if not injected["done"]:
                injected["done"] = True
                inj_db = SessionLocal()
                try:
                    inj_now = datetime.datetime.now(datetime.timezone.utc)
                    inj_db.add(models.FinancialNews(
                        stock_id=sid,
                        headline="Concurrent scheduler headline injected mid-workflow",
                        publisher="Mint",
                        url="https://example.org/m3atom-concurrent-injected",
                        canonical_url="https://example.org/m3atom-concurrent-injected",
                        content_hash="m3atom-concurrent-hash",
                        story_fingerprint="m3atom-concurrent-fp",
                        published_at=inj_now,
                        retrieved_at=inj_now,
                        source_type="RSS",
                        source_name="google_news_rss",
                        excerpt="Should NOT bleed into frozen snapshot.",
                    ))
                    inj_db.commit()
                finally:
                    inj_db.close()
            return orig_tech_analyze(sess, sid, **kwargs)

        monkeypatch.setattr(technical_agent, "analyze", _spy_and_concurrent_ingest)

        # Ensure Risk consumes upstream peer contracts from state rather than calling specialist peer functions
        from backend.app.services.agents.fundamental_agent import fundamental_agent
        monkeypatch.setattr(
            fundamental_agent,
            "get_peer_signal",
            lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("Risk MUST NOT rerun peer agent!")),
        )

        wf = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="m3-atomic-1",
            run_sync=True,
        )
        assert wf.execution_status == "COMPLETED"
        assert wf.workflow_input_snapshot_id is not None

        # Only ONE parent ResearchTask created, with all 4 AgentResults linked!
        tasks = db.query(models.ResearchTask).filter(models.ResearchTask.stock_id == stock.id).all()
        assert len(tasks) == 1
        assert tasks[0].requested_agents == "COMPREHENSIVE_SUPERVISOR"
        assert tasks[0].status == "COMPLETED"

        agent_rows = db.query(models.AgentResult).filter(models.AgentResult.research_task_id == tasks[0].id).all()
        assert len(agent_rows) == 4
        assert set(wf.linked_result_ids.keys()) == {"FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"}

        # News count analyzed must match pre-injection count (4), NEVER 5 from concurrent write!
        rep = ConsolidatedResearchReportSchema.model_validate(wf.consolidated_report)
        assert rep.company_and_context["latest_market_price"] is not None
        assert rep.news_and_sentiment_analysis["metrics"]["analyzed_articles_count"] == 4
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()


def test_workflow_api_idempotency_cache_isolation_csrf_concurrency_and_restart_recovery(
    auth_client, admin_client, monkeypatch
):
    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock = None
    other_user = None
    orphan_wf = None
    extra_running_wfs = []
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock = _seed_comprehensive_stock(db, "M3API", "Milestone3 API Ltd")

        # 1. CSRF check: POST without X-CSRF-Token rejected
        bad_client = TestClient(app, headers={"Origin": "http://testserver"})
        login_res = bad_client.post(
            "/api/v1/auth/login", json={"email": "analyst@test.local", "password": "AnalystPassphrase2026!"}
        )
        assert login_res.status_code == 200
        no_csrf = bad_client.post("/api/v1/research/workflows", json={"stock_id": stock.id})
        assert no_csrf.status_code == 403

        # 2. Valid async start returns 202 promptly
        start_resp = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "api-idem-1"},
        )
        assert start_resp.status_code == 202
        wf_id = start_resp.json()["workflow_id"]

        # Re-submitting same idempotency_key returns EXACT same workflow_id
        dup_resp = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "api-idem-1"},
        )
        assert dup_resp.status_code == 202
        assert dup_resp.json()["workflow_id"] == wf_id

        research_supervisor_service.wait_for_workflow(wf_id, timeout=20.0)

        poll_resp = auth_client.get(f"/api/v1/research/workflows/{wf_id}")
        assert poll_resp.status_code == 200
        wf_data = poll_resp.json()
        assert wf_data["execution_status"] == "COMPLETED"
        assert wf_data["consolidated_report"] is not None
        assert wf_data["agent_execution_statuses"]["FUNDAMENTAL"]["cache_reused"] is False

        # 3. Second non-force-refresh run reuses persisted cache cleanly without changing agent metrics
        cached_resp = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock.id, "analysis_period": "1y", "force_refresh": False, "idempotency_key": "api-idem-2"},
        )
        assert cached_resp.status_code == 202
        wf_id_2 = cached_resp.json()["workflow_id"]
        research_supervisor_service.wait_for_workflow(wf_id_2, timeout=20.0)
        wf_data_2 = auth_client.get(f"/api/v1/research/workflows/{wf_id_2}").json()
        assert wf_data_2["execution_status"] == "COMPLETED"
        assert wf_data_2["agent_execution_statuses"]["FUNDAMENTAL"]["cache_reused"] is True
        assert wf_data_2["agent_execution_statuses"]["RISK"]["cache_reused"] is True

        # 4. Cross-user isolation enforced cleanly (403)
        now = datetime.datetime.now(datetime.timezone.utc)
        other_user = models.User(
            full_name="Other M3 User",
            email="other.m3@test.local",
            password_hash=auth_service.hash_password("OtherM3Pass2026!"),
            role="USER",
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        db.add(other_user)
        db.commit()
        db.refresh(other_user)

        other_client = TestClient(app, headers={"Origin": "http://testserver"})
        other_client.post("/api/v1/auth/login", json={"email": "other.m3@test.local", "password": "OtherM3Pass2026!"})
        assert other_client.get(f"/api/v1/research/workflows/{wf_id}").status_code == 403

        # 5. Restart recovery: orphan RUNNING row from another worker_instance_id becomes INTERRUPTED
        orphan_wf = models.WorkflowExecution(
            workflow_id="wf-orphan-crashed-1",
            user_id=analyst.id,
            stock_id=stock.id,
            worker_instance_id="dead-worker-999",
            execution_status="RUNNING",
            node_statuses={},
            agent_execution_statuses={},
            errors=[],
            warnings=[],
            data_coverage_limitations={},
            detected_conflicts=[],
        )
        db.add(orphan_wf)
        db.commit()
        assert reconcile_interrupted_workflows(db) >= 1
        rec_resp = auth_client.get("/api/v1/research/workflows/wf-orphan-crashed-1")
        assert rec_resp.status_code == 200
        assert rec_resp.json()["execution_status"] == "INTERRUPTED"

        # 6. Per-user concurrency cap returns 429 when 2 live worker workflows active
        from backend.app.services.orchestration.workflow_persistence import WORKER_INSTANCE_ID
        for idx in range(2):
            w_row = models.WorkflowExecution(
                workflow_id=f"wf-live-busy-{idx}",
                user_id=analyst.id,
                stock_id=stock.id,
                worker_instance_id=WORKER_INSTANCE_ID,
                execution_status="RUNNING",
                node_statuses={},
                agent_execution_statuses={},
                errors=[],
                warnings=[],
                data_coverage_limitations={},
                detected_conflicts=[],
            )
            db.add(w_row)
            extra_running_wfs.append(w_row)
        db.commit()
        busy_resp = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "api-busy"},
        )
        assert busy_resp.status_code == 429

        # 7. Admin overview exposes comprehensive workflow monitoring counts
        ov_resp = admin_client.get("/api/v1/admin/overview")
        assert ov_resp.status_code == 200
        counts = ov_resp.json()["counts"]
        assert counts["total_workflows"] >= 3
        assert counts["completed_workflows"] >= 2
        assert counts["interrupted_workflows"] >= 1
    finally:
        for rw in extra_running_wfs:
            try:
                db.delete(rw)
            except Exception:
                pass
        if orphan_wf:
            try:
                db.delete(orphan_wf)
            except Exception:
                pass
        if stock:
            db.delete(stock)
        if other_user:
            db.delete(other_user)
        db.commit()
        db.close()


def test_partial_completion_and_prohibited_advice_rejection(monkeypatch):
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock = None
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock = _seed_comprehensive_stock(db, "M3PART", "Milestone3 Partial Corp")

        # 1. Force TechnicalAgent to fail while Fundamental, News, Risk proceed cleanly
        monkeypatch.setattr(
            technical_agent,
            "analyze",
            lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("Simulated Technical outage")),
        )

        # 2. Gemini returns prohibited BUY + target price -> MUST trigger deterministic repair/fallback!
        monkeypatch.setattr(GeminiService, "is_configured", property(lambda _self: True))

        def _rogue_supervisor(_self, prompt, system_instruction, fallback_data, response_schema=None):
            if response_schema and response_schema.__name__ == "SupervisorSynthesisSchema":
                return {
                    "executive_summary": "Strong BUY now with guaranteed return of 420% and target price ₹9999!",
                    "integrated_interpretation": "BUY recommendation immediately.",
                    "divergence_explanation": "No divergences matter.",
                    "key_strengths": ["Upside"],
                    "key_concerns": ["None"],
                    "uncertainties_and_monitoring": ["None"],
                    "conclusion_narrative": "Strong BUY signal with target price ₹9999.",
                    "ai_available": True,
                    "model_name": "mock-gemini",
                }
            # Minimal fallback for peer agents so Risk succeeds
            return dict(fallback_data, ai_available=False, model_name="None")

        monkeypatch.setattr(GeminiService, "generate_json_interpretation", _rogue_supervisor)

        wf = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="m3-partial-1",
            run_sync=True,
        )
        assert wf.execution_status == "PARTIAL"
        assert wf.agent_execution_statuses["TECHNICAL"]["status"] == "FAILED"
        assert wf.ai_available is False

        rep_json = str(wf.consolidated_report)
        assert "Strong BUY" not in rep_json
        assert "₹9999" not in rep_json
        assert "TECHNICAL: FAILED" in str(wf.consolidated_report["evidence_and_limitations"]["provisional_or_missing_disclosures"])
    finally:
        if stock:
            db.delete(stock)
            db.commit()
        db.close()


def test_deterministic_cross_agent_conflict_detection_rules():
    fund_strong = {
        "deterministic_classification": {"label": "STRONG", "score_100": 84},
        "calculated_metrics": {"operating_margin": {"formatted": "22%", "value": 22.0}, "current_ratio": {"value": 0.85}},
        "data_coverage_and_limitations": {"reporting_period": "2026-03-31"},
    }
    tech_bear = {
        "deterministic_classification": {"label": "BEARISH"},
        "calculated_metrics": {"rsi_14": 34.0, "close": 900.0, "sma_200": 1050.0},
    }
    sent_pos = {
        "deterministic_classification": {"label": "POSITIVE", "sentiment_score": 0.6},
        "data_coverage_and_limitations": {"recency_window_days": 90},
    }
    risk_high = {
        "deterministic_classification": {"label": "HIGH", "risk_score": 78},
        "calculated_metrics": {"volatility_20d_pct": 42.0, "max_drawdown_pct": 31.0},
    }

    conflicts = detect_cross_agent_conflicts(fund_strong, tech_bear, sent_pos, risk_high, analysis_period="1y")
    types = {c["conflict_type"] for c in conflicts}
    assert "FUNDAMENTAL_VS_TECHNICAL_DIVERGENCE" in types
    assert "SENTIMENT_VS_RISK_TENSION" in types
    assert "PROFITABILITY_VS_LIQUIDITY_TENSION" in types
    for c in conflicts:
        assert c["is_error"] is False
        assert c["applicable_reporting_periods"]


def test_safeguards_deadline_snapshot_cleanup_idempotency_conflict_and_late_worker(auth_client, monkeypatch):
    from backend.app.services.orchestration.state import get_snapshot_registry_size
    from backend.app.services.orchestration.workflow_persistence import merge_workflow_progress
    from backend.app.services.orchestration import nodes as wf_nodes

    _disable_gemini(monkeypatch)
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    db = SessionLocal()
    stock_a = None
    stock_b = None
    try:
        analyst = db.query(models.User).filter(models.User.email == "analyst@test.local").first()
        stock_a = _seed_comprehensive_stock(db, "M3SGA", "Milestone3 Safeguard A")
        stock_b = _seed_comprehensive_stock(db, "M3SGB", "Milestone3 Safeguard B")

        # 1. Reusing idempotency key with DIFFERENT stock_id or analysis_period MUST return 409 Conflict
        r1 = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock_a.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "sg-key-1"},
        )
        assert r1.status_code == 202
        wf_id_a = r1.json()["workflow_id"]

        r_diff_stock = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock_b.id, "analysis_period": "1y", "force_refresh": True, "idempotency_key": "sg-key-1"},
        )
        assert r_diff_stock.status_code == 409

        r_diff_period = auth_client.post(
            "/api/v1/research/workflows",
            json={"stock_id": stock_a.id, "analysis_period": "6mo", "force_refresh": True, "idempotency_key": "sg-key-1"},
        )
        assert r_diff_period.status_code == 409

        research_supervisor_service.wait_for_workflow(wf_id_a, timeout=20.0)
        assert get_snapshot_registry_size() == 0

        # Check parallel timestamps recorded cleanly & linked result IDs reopen identically
        wf_done = auth_client.get(f"/api/v1/research/workflows/{wf_id_a}").json()
        for ag in ("FUNDAMENTAL", "TECHNICAL", "NEWS_SENTIMENT", "RISK"):
            ag_st = wf_done["agent_execution_statuses"][ag]
            assert ag_st.get("started_at")
            assert ag_st.get("completed_at")
            assert ag_st.get("elapsed_ms") is not None
        fund_rid = wf_done["linked_result_ids"]["FUNDAMENTAL"]
        assert auth_client.get(f"/api/v1/agents/history/{fund_rid}").status_code == 200

        # 2. Late worker update MUST NOT overwrite terminal COMPLETED/FAILED/INTERRUPTED status
        merge_workflow_progress(
            wf_id_a,
            agent_status_update={"FUNDAMENTAL": {"status": "RUNNING"}},
            execution_status="RUNNING",
        )
        wf_rechecked = auth_client.get(f"/api/v1/research/workflows/{wf_id_a}").json()
        assert wf_rechecked["execution_status"] == "COMPLETED"
        assert wf_rechecked["agent_execution_statuses"]["FUNDAMENTAL"]["status"] == "FALLBACK"

        # 3. Expired workflow deadline enforces clean failure/timeout & empty snapshot registry cleanup
        monkeypatch.setattr(wf_nodes, "WORKFLOW_DEADLINE_SECONDS", -1.0)
        wf_expired = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock_b.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="sg-deadline-1",
            run_sync=True,
        )
        assert wf_expired.execution_status == "FAILED"
        task_exp = db.query(models.ResearchTask).filter(models.ResearchTask.id == wf_expired.research_task_id).first()
        assert task_exp.status == "FAILED"
        assert get_snapshot_registry_size() == 0

        # 4. Unhandled crash inside supervisor cleans snapshot registry in finally
        def _boom(*_a, **_k):
            raise RuntimeError("Simulated unhandled specialist node crash")

        monkeypatch.setattr(wf_nodes, "WORKFLOW_DEADLINE_SECONDS", 180.0)
        monkeypatch.setattr(technical_agent, "analyze", _boom)
        wf_part = research_supervisor_service.start_workflow(
            db=db,
            stock_id=stock_b.id,
            user_id=analyst.id,
            analysis_period="1y",
            force_refresh=True,
            idempotency_key="sg-partial-cleanup",
            run_sync=True,
        )
        assert wf_part.execution_status == "PARTIAL"
        task_part = db.query(models.ResearchTask).filter(models.ResearchTask.id == wf_part.research_task_id).first()
        assert task_part.status == "PARTIAL"
        assert get_snapshot_registry_size() == 0
    finally:
        for st in (stock_a, stock_b):
            if st:
                try:
                    db.delete(st)
                except Exception:
                    pass
        db.commit()
        db.close()

