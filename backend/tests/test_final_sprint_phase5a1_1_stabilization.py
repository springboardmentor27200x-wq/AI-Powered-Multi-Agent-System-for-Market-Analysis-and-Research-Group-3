"""Phase 5A.1.1 Stabilization Regression Tests: Read-Only GET /resolve, CSRF, Config Precedence & Cache Freshness."""

from concurrent.futures import ThreadPoolExecutor
import datetime
from pathlib import Path
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient

from backend.app.core.config import Settings, settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.orchestration.supervisor import research_supervisor_service
from backend.app.services.orchestration.workflow_persistence import _evaluate_evidence_freshness
from backend.app.services.provider_governance import gemini_quota_manager


def _register_and_login(email: str, password: str = "SecureUserPass2026!"):
    c = TestClient(app, headers={"Origin": "http://testserver"})
    reg = c.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Phase 5A1.1 Auditor",
            "email": email,
            "password": password,
            "confirm_password": password,
            "accepted_terms": True,
            "organization": "Test Org",
            "professional_role": "Equity Analyst",
        },
    )
    assert reg.status_code == 201, reg.text
    uid = reg.json()["user"]["id"]
    lgn = c.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert lgn.status_code == 200, lgn.text
    c.headers.update({"X-CSRF-Token": lgn.json()["csrf_token"]})
    return c, uid


def test_5a11_security_get_resolve_readonly_csrf_and_concurrent_post_dedup(monkeypatch):
    ensure_calls = {"n": 0}
    gemini_calls = {"n": 0}
    monkeypatch.setattr(
        data_service,
        "ensure_stock_data_available",
        lambda *a, **kw: (ensure_calls.__setitem__("n", ensure_calls["n"] + 1), {})[1],
    )
    monkeypatch.setattr(
        gemini_service,
        "call_structured_interpretation",
        lambda **kw: (
            gemini_calls.__setitem__("n", gemini_calls["n"] + 1),
            {"ai_available": False, "model_name": "None", "summary": "Mock", "narrative": "Mock"},
        )[1],
    )

    c1, u1_id = _register_and_login(f"p5a11_sec1_{uuid.uuid4().hex[:6]}@test.local")
    c2, _ = _register_and_login(f"p5a11_sec2_{uuid.uuid4().hex[:6]}@test.local")

    with SessionLocal() as db:
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        assert tcs is not None
        tcs_id = tcs.id

    # 1. Repeated GET /resolve?auto_initiate=true creates 0 DB rows, 0 data fetches, 0 Gemini calls
    for _ in range(3):
        r = c1.get(f"/api/v1/research/workflows/resolve?stock_id={tcs_id}&analysis_period=1y&auto_initiate=true")
        assert r.status_code == 200
        body = r.json()
        assert body["resolution_status"] == "NEEDS_INITIATION"
        assert body["auto_initiated"] is False

    assert ensure_calls["n"] == 0
    assert gemini_calls["n"] == 0
    with SessionLocal() as db:
        assert db.query(models.WorkflowExecution).filter(models.WorkflowExecution.user_id == u1_id).count() == 0
        assert db.query(models.ResearchTask).filter(models.ResearchTask.user_id == u1_id).count() == 0

    # 2. Missing CSRF token or disallowed Origin on POST /research/workflows -> 403 Forbidden
    no_csrf_client = TestClient(app, headers={"Origin": "http://testserver"})
    lgn = no_csrf_client.post(
        "/api/v1/auth/login",
        json={"email": "analyst@test.local", "password": "AnalystPassphrase2026!"},
    )
    assert lgn.status_code == 200
    assert no_csrf_client.post("/api/v1/research/workflows", json={"stock_id": tcs_id, "auto_resolve": True}).status_code == 403

    bad_origin = c1.post(
        "/api/v1/research/workflows",
        headers={"Origin": "https://evil-attacker.example"},
        json={"stock_id": tcs_id, "auto_resolve": True},
    )
    assert bad_origin.status_code == 403

    # 3. Concurrent authorized POST /research/workflows (auto_resolve=True) -> creates exactly ONE workflow
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = [
            pool.submit(
                c1.post,
                "/api/v1/research/workflows",
                json={"stock_id": tcs_id, "analysis_period": "1y", "auto_resolve": True, "idempotency_key": f"k-{i}"},
            )
            for i in range(3)
        ]
        resps = [f.result() for f in futs]

    for r in resps:
        assert r.status_code in (200, 202)
    wf_ids = {r.json()["workflow_id"] for r in resps}
    assert len(wf_ids) == 1
    wf_id = next(iter(wf_ids))
    research_supervisor_service.wait_for_workflow(wf_id, timeout=30.0)

    # 4. Subsequent POST with auto_resolve=True when already CACHED_VALID reuses same workflow without spawning a duplicate
    post_cached = c1.post(
        "/api/v1/research/workflows",
        json={"stock_id": tcs_id, "analysis_period": "1y", "auto_resolve": True, "idempotency_key": "k-later"},
    )
    assert post_cached.status_code in (200, 202)
    assert post_cached.json()["workflow_id"] == wf_id

    # Cross-user access stays blocked
    assert c2.get(f"/api/v1/research/workflows/{wf_id}").status_code == 403
    assert c2.get(f"/api/v1/research/workflows/resolve?stock_id={tcs_id}&analysis_period=1y").json()["workflow"] is None


def test_5a11_gemini_config_alias_precedence_dedup_and_timeout_failfast(monkeypatch):
    gemini_quota_manager.reset()

    # Alias precedence: GEMINI_TIMEOUT_SECONDS beats legacy GEMINI_TIMEOUT when both present
    s_both = Settings(GEMINI_TIMEOUT_SECONDS=15, GEMINI_TIMEOUT=30, GEMINI_API_KEY="k")
    assert s_both.GEMINI_TIMEOUT_SECONDS == 15
    assert settings.GEMINI_TIMEOUT_SECONDS == 15

    # Explicit ordered GEMINI_FALLBACK_MODELS beats legacy GEMINI_FALLBACK_MODEL + deduplicates
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-cfg")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "gemini-3.5-flash")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODELS", "gemini-3.1-flash-lite, gemini-3.5-flash, gemini-3.1-flash-lite")
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)

    svc = GeminiService()
    assert svc._client_timeout_seconds == 15
    assert svc.get_candidate_models() == [
        "gemini-3.5-flash-lite",
        "gemini-3.1-flash-lite",
        "gemini-3.5-flash",
    ]

    # Mock primary 15s timeout -> skips same-model retries cleanly and hits first fallback (gemini-3.1-flash-lite)
    seen = []

    class _MockTimeout(Exception):
        pass

    def _gen(model, contents, config):
        seen.append(model)
        if model == "gemini-3.5-flash-lite":
            raise _MockTimeout("ReadTimeout: timed out after 15s")
        return SimpleNamespace(
            text='{"summary": "Mock grounded fallback.", "overall_technical_bias": "NEUTRAL"}',
            usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=20, total_token_count=120),
        )

    svc._client = SimpleNamespace(models=SimpleNamespace(generate_content=_gen))
    res = svc.generate_json_interpretation("Prompt", "Sys", {"summary": "Deterministic fallback"})
    assert seen == ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
    assert res["ai_available"] is True
    assert res["model_name"] == "gemini-3.1-flash-lite"

    # When all candidates fail -> deterministic fallback preserved cleanly
    svc._client = SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: (_ for _ in ()).throw(_MockTimeout("Timeout"))))
    res_fail = svc.generate_json_interpretation("Prompt", "Sys", {"summary": "Safe deterministic baseline"})
    assert res_fail["ai_available"] is False
    assert res_fail["model_name"] == "None"
    assert res_fail["summary"] == "Safe deterministic baseline"


def test_5a11_cache_freshness_ttl_weekend_missing_meta_and_loop_prevention(monkeypatch):
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *a, **kw: {})
    monkeypatch.setattr(
        gemini_service,
        "call_structured_interpretation",
        lambda **kw: {"ai_available": False, "model_name": "None", "summary": "Mock", "narrative": "Mock"},
    )

    client, _ = _register_and_login(f"p5a11_fresh_{uuid.uuid4().hex[:6]}@test.local")
    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        rel_id = rel.id

    # Create and finish initial workflow for RELIANCE
    post_w = client.post(
        "/api/v1/research/workflows",
        json={"stock_id": rel_id, "analysis_period": "1y", "force_refresh": False, "auto_resolve": True},
    )
    assert post_w.status_code in (200, 202)
    wf_id = post_w.json()["workflow_id"]
    research_supervisor_service.wait_for_workflow(wf_id, timeout=30.0)

    # Fresh -> CACHED_VALID
    r_fresh = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y")
    assert r_fresh.status_code == 200
    assert r_fresh.json()["resolution_status"] == "CACHED_VALID"
    assert r_fresh.json()["cache_reused"] is True

    # Age retrieved_at beyond DATA_CACHE_EXPIRY_MINUTES & NEWS_CACHE_EXPIRY_MINUTES on RELIANCE (keeping original values to restore)
    with SessionLocal() as db:
        old_dt = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)
        prices = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == rel_id).all()
        orig_price_rets = {p.id: p.retrieved_at for p in prices}
        news_rows = db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == rel_id).all()
        orig_news_rets = {n.id: n.retrieved_at for n in news_rows}

        for p in prices:
            p.retrieved_at = old_dt
        for n in news_rows:
            n.retrieved_at = old_dt
        db.commit()

    created_job_ids = []
    try:
        # 1. Expired TTL -> CACHE_STALE, preserves report, 0 Gemini/workflow creation
        r_stale = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y")
        assert r_stale.status_code == 200
        sd = r_stale.json()
        assert sd["resolution_status"] == "CACHE_STALE"
        assert sd["cache_stale"] is True
        assert sd["needs_initiation"] is False
        assert sd["refresh_recommended"] is True
        assert sd["workflow"]["workflow_id"] == wf_id

        # Auto-resolve POST when only TTL expired must NOT unnecessarily regenerate report!
        p_stale = client.post(
            "/api/v1/research/workflows",
            json={"stock_id": rel_id, "analysis_period": "1y", "auto_resolve": True, "idempotency_key": "no-regen-on-ttl"},
        )
        assert p_stale.status_code in (200, 202)
        assert p_stale.json()["workflow_id"] == wf_id

        # 2. Failed provider job -> refresh_recommended becomes False to prevent infinite retry loops
        with SessionLocal() as db:
            fail_job = models.IngestionJob(
                job_type="MANUAL_REFRESH",
                stock_id=rel_id,
                status="FAILED",
                error_details="Simulated upstream outage",
                completed_at=datetime.datetime.now(datetime.timezone.utc),
            )
            db.add(fail_job)
            db.commit()
            db.refresh(fail_job)
            created_job_ids.append(fail_job.id)

        r_fail_cool = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y")
        assert r_fail_cool.status_code == 200
        assert r_fail_cool.json()["resolution_status"] == "CACHE_STALE"
        assert r_fail_cool.json()["refresh_recommended"] is False
        assert r_fail_cool.json()["freshness_details"]["provider_cooldown_active"] is True

        # 3. Successful refresh (IngestionJob COMPLETED) with unchanged DB evidence -> returns CACHED_VALID with 0 Gemini calls!
        with SessionLocal() as db:
            ok_job = models.IngestionJob(
                job_type="MANUAL_REFRESH",
                stock_id=rel_id,
                status="COMPLETED",
                records_ingested=0,
                records_skipped=30,
                completed_at=datetime.datetime.now(datetime.timezone.utc),
            )
            db.add(ok_job)
            db.commit()
            db.refresh(ok_job)
            created_job_ids.append(ok_job.id)

        r_revalidated = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y")
        assert r_revalidated.status_code == 200
        assert r_revalidated.json()["resolution_status"] == "CACHED_VALID"
        assert r_revalidated.json()["workflow"]["workflow_id"] == wf_id

        # 4. Missing retrieval metadata (retrieved_at=None) -> MISSING_METADATA / CACHE_STALE disclosure
        class _MissingRetQuery:
            def __init__(self, orig_q):
                self._q = orig_q
            def filter(self, *a, **kw):
                self._q = self._q.filter(*a, **kw)
                return self
            def order_by(self, *a, **kw):
                self._q = self._q.order_by(*a, **kw)
                return self
            def count(self):
                return self._q.count()
            def first(self):
                row = self._q.first()
                if isinstance(row, models.MarketPrice):
                    return SimpleNamespace(date=row.date, retrieved_at=None)
                return row

        with SessionLocal() as db:
            orig_query = db.query
            monkeypatch.setattr(db, "query", lambda *a, **kw: _MissingRetQuery(orig_query(*a, **kw)))
            miss_res = _evaluate_evidence_freshness(db, rel_id)
            assert miss_res["is_fresh"] is False
            assert miss_res["missing_metadata"] is True
            assert miss_res["status"] == "MISSING_METADATA"
            assert any("missing" in r.lower() for r in miss_res["reasons"])

        # 5. Weekend market closure check: Saturday evaluating Friday EOD bar retrieved after 15:30 IST stays market-fresh
        with SessionLocal() as db:
            fri_date = datetime.date(2026, 12, 18)  # Friday
            sat_utc = datetime.datetime(2026, 12, 19, 6, 0, tzinfo=datetime.timezone.utc)
            fri_ret = datetime.datetime(2026, 12, 18, 12, 0, tzinfo=datetime.timezone.utc)  # 17:30 IST Friday
            for n in db.query(models.FinancialNews).filter(models.FinancialNews.stock_id == rel_id).all():
                n.retrieved_at = sat_utc - datetime.timedelta(minutes=5)
            p_latest = (
                db.query(models.MarketPrice)
                .filter(models.MarketPrice.stock_id == rel_id)
                .order_by(models.MarketPrice.date.desc())
                .first()
            )
            orig_latest_date = p_latest.date
            p_latest.date = fri_date
            p_latest.retrieved_at = fri_ret
            db.commit()
            wk_res = _evaluate_evidence_freshness(db, rel_id, now_utc=sat_utc)
            assert wk_res["market_stale"] is False
            assert wk_res["is_fresh"] is True
            p_latest.date = orig_latest_date
            db.commit()

        # Historical snapshot remains intact
        hist_r = client.get(f"/api/v1/research/workflows/{wf_id}")
        assert hist_r.status_code == 200
        assert hist_r.json()["is_report_persisted"] is True
    finally:
        with SessionLocal() as db:
            if created_job_ids:
                db.query(models.IngestionJob).filter(models.IngestionJob.id.in_(created_job_ids)).delete(synchronize_session=False)
            for pid, dt in orig_price_rets.items():
                db.query(models.MarketPrice).filter(models.MarketPrice.id == pid).update({"retrieved_at": dt})
            for nid, dt in orig_news_rets.items():
                db.query(models.FinancialNews).filter(models.FinancialNews.id == nid).update({"retrieved_at": dt})
            db.commit()


def test_5a11_frontend_sequence_and_loop_guards_present():
    src = Path("frontend/src/pages/ComprehensiveResearch.jsx").read_text(encoding="utf-8")
    assert "fetchSeqRef" in src
    assert "resolveSeqRef" in src
    assert "attemptedRefreshKeysRef" in src
    assert "isMountedRef" in src
    assert "autoResolve: true" in src
