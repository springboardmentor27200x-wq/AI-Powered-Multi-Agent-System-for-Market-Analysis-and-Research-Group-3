"""Phase 5A.1 Acceptance & Regression Tests: Dynamic Selection, Cache-First Auto-Research, Fast Paths & Timeouts."""

from concurrent.futures import ThreadPoolExecutor
import datetime
import time
from types import SimpleNamespace
import uuid

from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.agents.risk_agent import risk_agent
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import GeminiService, gemini_service
from backend.app.services.orchestration.supervisor import research_supervisor_service
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.provider_governance import gemini_quota_manager


def _make_auth_user(email: str, password: str = "SecureUserPass2026!"):
    client = TestClient(app, headers={"Origin": "http://testserver"})
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Phase 5A1 Tester",
            "email": email,
            "password": password,
            "confirm_password": password,
            "accepted_terms": True,
            "organization": "Test Org",
            "professional_role": "Equity Analyst",
        },
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["user"]["id"]
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    client.headers.update({"X-CSRF-Token": res.json()["csrf_token"]})
    return client, user_id


def test_phase5a1_infy_selection_and_recent_quick_select_isolation(monkeypatch):
    # Track ensure_stock_data_available invocations without calling live networks
    ensure_calls = []

    def _fake_ensure(db, stock, period="1y", force_refresh=False, include_documents=True, parallel_collect=True):
        ensure_calls.append((stock.ticker, include_documents, parallel_collect))
        return {}

    monkeypatch.setattr(data_service, "ensure_stock_data_available", _fake_ensure)

    gemini_calls = {"n": 0}
    monkeypatch.setattr(
        gemini_service,
        "call_structured_interpretation",
        lambda **kw: (gemini_calls.__setitem__("n", gemini_calls["n"] + 1), {"ai_available": False})[1],
    )

    c1, u1_id = _make_auth_user(f"p5a1_u1_{uuid.uuid4().hex[:6]}@test.local")
    c2, u2_id = _make_auth_user(f"p5a1_u2_{uuid.uuid4().hex[:6]}@test.local")

    # 1. Search Infosys -> 1 SearchHistory record, 0 workflows, 0 Gemini calls
    aid = str(uuid.uuid4())
    s_res = c1.get(f"/api/v1/stocks/search?q=Infosys&search_action_id={aid}")
    assert s_res.status_code == 200
    s_json = s_res.json()
    assert s_json["total_matches"] >= 1
    assert any(item["ticker"] == "INFY" for item in s_json["results"])
    hist_id = s_json["history_id"]
    assert gemini_calls["n"] == 0

    # 2. Select INFY -> fast workspace selection (include_documents=False), updates SearchHistory -> SELECTED
    sel = c1.post(
        f"/api/v1/stocks/select?ticker=INFY&exchange=NSE&bse_code=500209&history_id={hist_id}&search_action_id={aid}&source_surface=STOCK_EXPLORER"
    )
    assert sel.status_code == 200
    infy_data = sel.json()
    assert infy_data["ticker"] == "INFY"
    assert ensure_calls and ensure_calls[-1][0] == "INFY" and ensure_calls[-1][1] is False

    # Recent explored endpoint immediately reflects INFY for User 1, NOT for User 2
    rec1 = c1.get("/api/v1/market-intelligence/recent-companies")
    assert rec1.status_code == 200
    rec1_tickers = [it["ticker"] for it in ((rec1.json() or {}).get("items") or [])]
    assert "INFY" in rec1_tickers

    rec2 = c2.get("/api/v1/market-intelligence/recent-companies")
    assert rec2.status_code == 200
    rec2_tickers = [it["ticker"] for it in ((rec2.json() or {}).get("items") or [])]
    assert "INFY" not in rec2_tickers

    # Select second NSE equity (HDFCBANK) cleanly via Quick Select without creating artificial search_history rows
    sel_hdfc = c1.post("/api/v1/stocks/select?ticker=HDFCBANK&exchange=NSE&source_surface=QUICK_SELECT")
    assert sel_hdfc.status_code == 200
    assert sel_hdfc.json()["ticker"] == "HDFCBANK"

    with SessionLocal() as db:
        sh_cnt = db.query(models.SearchHistory).filter(models.SearchHistory.user_id == u1_id).count()
        assert sh_cnt == 1  # Only Infosys intentional search; QUICK_SELECT did not pollute search_history
        wf_cnt = db.query(models.WorkflowExecution).filter(models.WorkflowExecution.user_id == u1_id).count()
        assert wf_cnt == 0
    assert gemini_calls["n"] == 0


def test_phase5a1_cache_first_workflow_resolve_dedup_and_invalidation(monkeypatch):
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *a, **kw: {})
    gemini_calls = {"n": 0}

    def _mock_gemini(**kw):
        gemini_calls["n"] += 1
        return {"ai_available": False, "model_name": "None", "summary": "Deterministic mock", "narrative": "Deterministic mock"}

    monkeypatch.setattr(gemini_service, "call_structured_interpretation", _mock_gemini)

    client, user_id = _make_auth_user(f"p5a1_wf_{uuid.uuid4().hex[:6]}@test.local")
    other_client, _ = _make_auth_user(f"p5a1_wf_other_{uuid.uuid4().hex[:6]}@test.local")

    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        assert rel is not None
        rel_id = rel.id

    # 1. With auto_initiate=false on clean user -> MANUAL_REQUIRED, 0 workflows created
    r_manual = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y&auto_initiate=false")
    assert r_manual.status_code == 200
    assert r_manual.json()["resolution_status"] == "MANUAL_REQUIRED"
    assert r_manual.json()["workflow"] is None

    # 2. Read-only GET with auto_initiate=true reports NEEDS_INITIATION without creating DB rows;
    #    concurrent CSRF-protected POST initiation (StrictMode double mount) creates only ONE workflow!
    r_needs = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y&auto_initiate=true")
    assert r_needs.status_code == 200
    assert r_needs.json()["resolution_status"] == "NEEDS_INITIATION"
    assert r_needs.json()["auto_initiated"] is False

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(
            client.post,
            "/api/v1/research/workflows",
            json={"stock_id": rel_id, "analysis_period": "1y", "force_refresh": False, "auto_resolve": True, "idempotency_key": f"auto-1-{rel_id}"},
        )
        f2 = pool.submit(
            client.post,
            "/api/v1/research/workflows",
            json={"stock_id": rel_id, "analysis_period": "1y", "force_refresh": False, "auto_resolve": True, "idempotency_key": f"auto-2-{rel_id}"},
        )
        res1, res2 = f1.result(), f2.result()

    assert res1.status_code in (200, 202) and res2.status_code in (200, 202)
    d1, d2 = res1.json(), res2.json()
    wf_id = d1["workflow_id"]
    assert d2["workflow_id"] == wf_id

    # Wait for background workflow completion
    research_supervisor_service.wait_for_workflow(wf_id, timeout=30.0)

    # 3. Reopening resolves from cache (`CACHED_VALID`) with ZERO Gemini calls
    calls_before = gemini_calls["n"]
    r_cached = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y&auto_initiate=true")
    assert r_cached.status_code == 200
    rc_data = r_cached.json()
    assert rc_data["resolution_status"] == "CACHED_VALID"
    assert rc_data["cache_reused"] is True
    assert rc_data["auto_initiated"] is False
    assert rc_data["workflow"]["workflow_id"] == wf_id
    assert gemini_calls["n"] == calls_before

    # Verify node timing instrumentation recorded real elapsed_ms on pipeline nodes
    nodes_meta = rc_data["workflow"].get("node_statuses") or {}
    for k in ("validate_request", "prepare_data", "capture_shared_snapshot", "supervisor_synthesis", "validate_report", "persist_report"):
        assert (nodes_meta.get(k) or {}).get("elapsed_ms") is not None

    # 4. Another user is completely isolated from User 1's cached report
    assert other_client.get(f"/api/v1/research/workflows/{wf_id}").status_code == 403
    r_other = other_client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y&auto_initiate=false")
    assert r_other.status_code == 200
    assert r_other.json()["workflow"] is None

    # 5. Data change (new MarketPrice inserted) invalidates fingerprint and read-only GET sees NEEDS_INITIATION;
    #    POST creates a NEW workflow cleanly while keeping old historical snapshot immutable
    with SessionLocal() as db:
        new_bar = models.MarketPrice(
            stock_id=rel_id,
            date=datetime.date(2026, 12, 22),
            open=1395.0,
            high=1410.0,
            low=1388.0,
            close=1405.0,
            adj_close=1405.0,
            volume=1500000,
            source="test_invalidation_bar",
            retrieved_at=datetime.datetime.now(datetime.timezone.utc),
        )
        db.add(new_bar)
        db.commit()
        bar_id = new_bar.id

    try:
        r_invalid = client.get(f"/api/v1/research/workflows/resolve?stock_id={rel_id}&analysis_period=1y&auto_initiate=true")
        assert r_invalid.status_code == 200
        assert r_invalid.json()["resolution_status"] == "NEEDS_INITIATION"
        assert r_invalid.json()["evidence_changed"] is True

        p_new = client.post(
            "/api/v1/research/workflows",
            json={"stock_id": rel_id, "analysis_period": "1y", "force_refresh": False, "auto_resolve": True, "idempotency_key": f"auto-new-{bar_id}"},
        )
        assert p_new.status_code in (200, 202)
        new_wf_id = p_new.json()["workflow_id"]
        assert new_wf_id != wf_id
        research_supervisor_service.wait_for_workflow(new_wf_id, timeout=30.0)

        # Original historical snapshot remains immutable
        orig_res = client.get(f"/api/v1/research/workflows/{wf_id}")
        assert orig_res.status_code == 200
        assert orig_res.json()["workflow_id"] == wf_id
    finally:
        with SessionLocal() as db:
            db.query(models.MarketPrice).filter(models.MarketPrice.id == bar_id).delete()
            db.commit()


def test_phase5a1_copilot_glossary_formula_and_zero_inner_gemini(monkeypatch):
    assistant_rate_limiter.reset()
    gemini_calls = {"n": 0}
    risk_analyze_calls = {"n": 0}

    monkeypatch.setattr(
        risk_agent,
        "analyze",
        lambda *a, **kw: (risk_analyze_calls.__setitem__("n", risk_analyze_calls["n"] + 1), {})[1],
    )
    monkeypatch.setattr(type(gemini_service), "is_configured", property(lambda self: True))
    monkeypatch.setattr(
        gemini_service,
        "call_structured_interpretation",
        lambda **kw: (
            gemini_calls.__setitem__("n", gemini_calls["n"] + 1),
            {
                "ai_available": True,
                "model_name": "gemini-mock-p5a1",
                "answer_text": "Synthesized explanation grounded strictly on deterministic risk metrics.",
                "suggested_followups": ["Explain Value at Risk"],
                "token_usage": {"prompt_tokens": 500, "completion_tokens": 40, "total_tokens": 540},
            },
        )[1],
    )

    client, _ = _make_auth_user(f"p5a1_cop_{uuid.uuid4().hex[:6]}@test.local")
    conv = client.post("/api/v1/assistant/conversations", json={"title": "P5A1 Copilot"})
    assert conv.status_code == 201
    cuid = conv.json()["conversation_uid"]

    with SessionLocal() as db:
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        tcs_id = tcs.id

    # 1. Glossary lookup for P/E ratio returns plain English + Formula at 0 Gemini tokens
    r_pe = client.post(
        f"/api/v1/assistant/conversations/{cuid}/messages",
        json={"message": "What is P/E ratio?", "context": {"page_id": "overview"}, "idempotency_key": str(uuid.uuid4())},
    )
    assert r_pe.status_code == 200
    ans_pe = r_pe.json()["response"]["answer_text"]
    assert "In plain English:" in ans_pe
    assert "Formula:" in ans_pe
    assert gemini_calls["n"] == 0

    # 2. Complex open-ended risk explanation NEVER triggers hidden inner risk_agent.analyze() Gemini calls!
    r_risk = client.post(
        f"/api/v1/assistant/conversations/{cuid}/messages",
        json={
            "message": "Why was this risk classification assigned for TCS?",
            "context": {"page_id": "risk_agent", "stock_id": tcs_id, "analysis_period": "1y"},
            "idempotency_key": str(uuid.uuid4()),
        },
    )
    assert r_risk.status_code == 200
    assert risk_analyze_calls["n"] == 0
    assert gemini_calls["n"] == 1


def test_phase5a1_gemini_timeout_failfast_to_next_fallback(monkeypatch):
    gemini_quota_manager.reset()
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-key-timeout")
    monkeypatch.setattr(settings, "GEMINI_MODEL", "slow-model")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODEL", "fast-fallback")
    monkeypatch.setattr(settings, "GEMINI_FALLBACK_MODELS", "fast-fallback")
    monkeypatch.setattr(settings, "GEMINI_MAX_RETRIES", 2)

    svc = GeminiService()
    calls = []

    class _FakeTimeoutErr(Exception):
        pass

    def _gen(model, contents, config):
        calls.append(model)
        if model == "slow-model":
            raise _FakeTimeoutErr("ReadTimeout: timed out after 15s")
        return SimpleNamespace(text='{"summary": "Recovered fast", "overall_technical_bias": "NEUTRAL"}')

    svc._client = SimpleNamespace(models=SimpleNamespace(generate_content=_gen))
    res = svc.generate_json_interpretation("Prompt", "Sys", {"summary": "Fallback"})
    # Must fail fast on timeout from slow-model directly to fast-fallback (1 call per model, not 3 retries on timed-out model)
    assert calls == ["slow-model", "fast-fallback"]
    assert res["ai_available"] is True
    assert res["model_name"] == "fast-fallback"
