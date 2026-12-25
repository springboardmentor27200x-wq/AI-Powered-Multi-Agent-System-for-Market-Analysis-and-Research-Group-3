"""Final Sprint Phase 4 closure verification: Concurrent Multi-User Workload & Gemini Semaphore/Quota Stress."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient

from backend.app.db import models
from backend.app.db.session import SessionLocal
from backend.app.main import app
from backend.app.services.assistant.service import assistant_rate_limiter
from backend.app.services.data_service import data_service
from backend.app.services.gemini_service import gemini_service
from backend.app.services.orchestration import nodes as wf_nodes
from backend.app.services.orchestration.state import GEMINI_CONCURRENCY_LIMIT, get_snapshot_registry_size
from backend.app.services.orchestration.supervisor import research_supervisor_service


def _register_and_login(email: str, name: str, password: str = "StrongPass!2026"):
    client = TestClient(app, headers={"Origin": "http://testserver"})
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
    csrf = client.cookies.get("equitylens_csrf") or ""
    return client, csrf


def test_concurrent_multi_user_mixed_workload_and_quota_degradation(monkeypatch):
    """
    Runs 3 authenticated users concurrently executing:
      - LangGraph comprehensive research workflows
      - Specialist agent endpoints
      - Copilot conversations (including duplicate idempotency + per-user rate limit burst)
      - Per-stock data refresh lock
    Verifies bounded semaphore concurrency, zero deadlocks, strict isolation, and graceful quota fallback.
    """
    assistant_rate_limiter.reset()

    active_gemini = {"current": 0, "peak": 0, "calls": 0}
    gem_lock = threading.Lock()

    monkeypatch.setattr(type(gemini_service), "is_configured", property(lambda self: True))
    monkeypatch.setattr(data_service, "ensure_stock_data_available", lambda *_a, **_k: {"freshness_warnings": []})

    # Simulate realistic latency + quota exhaustion (call #4+ returns RATE_LIMIT fallback cleanly)
    def _controlled_gemini(prompt: str, system_instruction: str, fallback_data: dict, response_schema=None):
        with gem_lock:
            active_gemini["current"] += 1
            active_gemini["calls"] += 1
            call_num = active_gemini["calls"]
            if active_gemini["current"] > active_gemini["peak"]:
                active_gemini["peak"] = active_gemini["current"]
        try:
            time.sleep(0.08)
            if call_num % 4 == 0:
                return gemini_service._build_fallback_response(
                    fallback_data=fallback_data,
                    reason="429 RESOURCE_EXHAUSTED: Simulated quota exhaustion",
                )
            fb = dict(fallback_data)
            fb.update({
                "ai_available": True,
                "model_name": "gemini-concurrent-sim",
                "analysis_mode": "GEMINI_INTERPRETATION",
                "execution_status": "SUCCESS",
                "fallback_reason": None,
            })
            return fb
        finally:
            with gem_lock:
                active_gemini["current"] -= 1

    monkeypatch.setattr(gemini_service, "generate_json_interpretation", _controlled_gemini)

    client_a, csrf_a = _register_and_login("conc_a@test.local", "Concurrent User A")
    client_b, csrf_b = _register_and_login("conc_b@test.local", "Concurrent User B")
    client_c, csrf_c = _register_and_login("conc_c@test.local", "Concurrent User C")

    with SessionLocal() as db:
        rel = db.query(models.Stock).filter(models.Stock.ticker == "RELIANCE").first()
        tcs = db.query(models.Stock).filter(models.Stock.ticker == "TCS").first()
        ua = db.query(models.User).filter(models.User.email == "conc_a@test.local").first()
        ub = db.query(models.User).filter(models.User.email == "conc_b@test.local").first()
        assert rel and tcs and ua and ub
        rel_id, tcs_id, ua_id, ub_id = rel.id, tcs.id, ua.id, ub.id

    conv_a = client_a.post(
        "/api/v1/assistant/conversations",
        json={"context": {"stock_id": rel_id, "page_id": "risk_agent"}},
        headers={"X-CSRF-Token": csrf_a},
    ).json()["conversation_uid"]
    conv_b = client_b.post(
        "/api/v1/assistant/conversations",
        json={"context": {"stock_id": tcs_id, "page_id": "technical_agent"}},
        headers={"X-CSRF-Token": csrf_b},
    ).json()["conversation_uid"]

    def task_workflow_a():
        with SessionLocal() as db:
            wf = research_supervisor_service.start_workflow(
                db=db,
                stock_id=rel_id,
                user_id=ua_id,
                analysis_period="1y",
                force_refresh=True,
                idempotency_key="conc-wf-a",
                run_sync=True,
            )
            return ("wf_a", wf.workflow_id, wf.execution_status, wf.is_report_persisted)

    def task_workflow_b():
        with SessionLocal() as db:
            wf = research_supervisor_service.start_workflow(
                db=db,
                stock_id=tcs_id,
                user_id=ub_id,
                analysis_period="1y",
                force_refresh=True,
                idempotency_key="conc-wf-b",
                run_sync=True,
            )
            return ("wf_b", wf.workflow_id, wf.execution_status, wf.is_report_persisted)

    def task_specialist_c():
        r1 = client_c.get(f"/api/v1/agents/technical/{rel_id}")
        r2 = client_c.get(f"/api/v1/agents/risk/{tcs_id}")
        return ("spec_c", r1.status_code, r2.status_code)

    def task_copilot_a_idem():
        r = client_a.post(
            f"/api/v1/assistant/conversations/{conv_a}/messages",
            json={
                "message": "Why was Reliance assigned its risk rating?",
                "context": {"stock_id": rel_id, "page_id": "risk_agent"},
                "idempotency_key": "conc-cop-idem-a",
            },
            headers={"X-CSRF-Token": csrf_a},
        )
        return ("cop_a", r.status_code, r.json().get("assistant_message_id") if r.status_code == 200 else None)

    def task_copilot_b():
        r = client_b.post(
            f"/api/v1/assistant/conversations/{conv_b}/messages",
            json={
                "message": "Explain RSI and MACD for TCS",
                "context": {"stock_id": tcs_id, "page_id": "technical_agent"},
                "idempotency_key": "conc-cop-b-1",
            },
            headers={"X-CSRF-Token": csrf_b},
        )
        return ("cop_b", r.status_code, r.json()["response"]["authoritative_context"]["ticker"] if r.status_code == 200 else None)

    def task_locked_refresh():
        with SessionLocal() as db:
            with data_service._get_stock_lock(rel_id):
                time.sleep(0.05)
                cnt = db.query(models.MarketPrice).filter(models.MarketPrice.stock_id == rel_id).count()
                return ("refresh_lock", cnt > 0)

    created_wfs = []
    try:
        t0 = time.monotonic()
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [
                pool.submit(task_workflow_a),
                pool.submit(task_workflow_b),
                pool.submit(task_specialist_c),
                pool.submit(task_copilot_a_idem),
                pool.submit(task_copilot_a_idem),  # concurrent duplicate on same idempotency_key
                pool.submit(task_copilot_b),
                pool.submit(task_locked_refresh),
            ]
            results = [f.result(timeout=45) for f in futures]
        elapsed = time.monotonic() - t0

        res_map = {}
        cop_a_ids = set()
        for item in results:
            tag = item[0]
            res_map.setdefault(tag, []).append(item)
            if tag == "cop_a" and item[2] is not None:
                cop_a_ids.add(item[2])
            if tag in ("wf_a", "wf_b"):
                created_wfs.append(item[1])

        assert res_map["wf_a"][0][2] in ("COMPLETED", "PARTIAL") and res_map["wf_a"][0][3] is True
        assert res_map["wf_b"][0][2] in ("COMPLETED", "PARTIAL") and res_map["wf_b"][0][3] is True
        assert res_map["spec_c"][0][1] == 200 and res_map["spec_c"][0][2] == 200
        assert len(cop_a_ids) == 1  # Concurrent duplicate prevented
        assert res_map["cop_b"][0][1] == 200 and res_map["cop_b"][0][2] == "TCS"  # Zero cross-user context bleed
        assert res_map["refresh_lock"][0][1] is True

        # Shared Gemini concurrency semaphore bound respected across simultaneous workflows + Copilot
        assert active_gemini["peak"] <= GEMINI_CONCURRENCY_LIMIT
        assert elapsed < 35.0
        assert get_snapshot_registry_size() == 0

        # Verify per-user Copilot rate limiting triggers cleanly ONLY for bursting User C without blocking User B
        burst_statuses = []
        for idx in range(assistant_rate_limiter.max_requests + 2):
            r = client_c.post(
                f"/api/v1/assistant/conversations/{client_c.post('/api/v1/assistant/conversations', json={}, headers={'X-CSRF-Token': csrf_c}).json()['conversation_uid'] if idx == 0 else conv_c_uid}/messages",
                json={"message": "What is RSI?", "context": {"stock_id": rel_id}},
                headers={"X-CSRF-Token": csrf_c},
            )
            if idx == 0:
                conv_c_uid = r.json()["conversation_uid"]
            burst_statuses.append(r.status_code)
        assert 429 in burst_statuses
        # User B remains unblocked cleanly despite User C rate limit
        b_ok = client_b.post(
            f"/api/v1/assistant/conversations/{conv_b}/messages",
            json={"message": "What is P/E ratio?"},
            headers={"X-CSRF-Token": csrf_b},
        )
        assert b_ok.status_code == 200
    finally:
        with SessionLocal() as db:
            if created_wfs:
                db.query(models.WorkflowExecution).filter(
                    models.WorkflowExecution.workflow_id.in_(created_wfs)
                ).delete(synchronize_session=False)
                db.commit()
