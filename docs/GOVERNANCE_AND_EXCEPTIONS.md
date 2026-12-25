# EquityLens — Sanitized Architecture Governance & Exception Summary

**Protected Freeze Baseline:** `equitylens-phase5a1.1-baseline-2026-12-23` ([architecture_freeze_manifest.json](../architecture_freeze_manifest.json))  
**Verification Utility:** [verify_architecture_freeze.py](../scripts/verify_architecture_freeze.py)  
**Target Release Candidate Identifier:** `equitylens-v1.0.0-rc1`  
**Current Operational Schema Revision:** `0012_password_reset_tokens`

---

## 1. Governance Model

EquityLens protects deterministic financial computation, agent methodologies, LangGraph topology, and database migration safety through a layered change-control model:

1. **Baseline Freeze (`equitylens-phase5a1.1-baseline-2026-12-23`):** Established SHA-256 checksums across `119` strictly frozen backend/config/test files (`Category A`) and `61` logic-protected frontend/supporting files (`Category B`), plus `backend/app/data/evaluation_baseline.json`.
2. **Scoped Exception Waves:** Every post-freeze hardening, customer literacy, portability, or test-isolation change is strictly bounded, verified by regression suites and independent evaluation checks, and forbidden from altering analytical scoring rules (`fund-v5-wave-d`, `tech-v4-wave-c`, `news-v4-wave-c`, `risk-v5-wave-d`).
3. **Private Record Hygiene:** Detailed local audit trails, machine-specific backup manifests, incident forensic reports, and personal-path historical ledgers are retained outside the tracked Git repository (and excluded via `.gitignore`) rather than rewriting historical records or exposing local environment details.

---

## 2. Authorized Change-Control Waves (Sanitized Summary)

| Wave | Scope Summary | Affected Layers | Analytical Core Impact |
|---|---|---|---|
| **Phase 5A.2 (Customer UX)** | Progressive disclosure explanations (`MetricCard`), standalone client-side Investment Explorer (`investmentExplorerMath.js`), visual hierarchy & contextual page guides | Frontend presentation components & educational data only | None (`0` financial calculation or agent scoring changes) |
| **Phase 5A.4B Wave 1 (Security & Recovery)** | `0012_password_reset_tokens` migration, `/forgot-password`, `/reset-password`, `/change-password`, strict `(scheme, host, port)` `verify_origin`, HTTP security headers, `ErrorBoundary` dev-gating, `INDEX` coverage health scoping, sanitized 500 error codes, production startup config validation, same-origin test headers | Auth/security routes & services, `config.py`, `db_health_service.py`, `vite.config.js`, frontend auth pages, pytest fixtures | None (`0` specialist agent, LangGraph, or Gemini prompt changes) |
| **Phase 5A.4B Wave 2 (Comprehension UX)** | Beginner metric explanations (`39` topics), risk drawdown illustration helper (`riskDrawdownIllustration.js`), `320px` responsive layout fixes, Research Start-Here orientation | Frontend presentation components & static literacy modules only | None (`investmentExplorerMath.js` & backend untouched) |
| **Phase 5A.4B Wave 3 (Reliability & Startup Safety)** | Bounded async password-reset dispatcher (`PasswordRecoveryDispatcher`), manual refresh cooldown/concurrency/equity guards, startup schema compatibility gate (`allow_create_all=False` outside test DBs), `--workers 1` topology check, `STOCK_SELECTION_PERSIST_ERROR` surface recovery, document source count reconciliation | Startup lifecycle, `auth.py`/`email_service.py`, `refresh.py`/`data_service.py`, `stocks.py`/`workflows.py`, frontend context recovery, regression tests | None (core financial formulas, LangGraph orchestration & Gemini governance untouched) |
| **Phase 5B.2 (`PORT-01` Portability)** | Replaced machine-specific scratch path inside `backend/tests/evaluation_runner.py` with stdlib temporary/env scratch resolution and added `--update-baseline` / `--cleanup` safeguards | `backend/tests/evaluation_runner.py` only | None (`33` evaluation assertions & frozen `evaluation_baseline.json` unchanged) |
| **Phase 5B.2R (`ISOL-01`..`ISOL-05` DB Isolation)** | Created `backend/tests/db_isolation.py` and `test_db_isolation_guards.py`; removed operational/superuser fallback DSNs from `conftest.py`, `evaluation_runner.py`, and `test_phase5a4b_wave3_hardening.py`; paired with non-superuser PostgreSQL roles (`equitylens_migrator`, `equitylens_app`, `equitylens_test`) | `backend/tests/` harness & test modules only (`backend/app/**`, migrations, and `frontend/**` untouched) | None |

---

## 3. Repository & Licensing Governance Status

- **Target Git Repository Policy:** Intended for a **Private** repository (`EquityLens`) during academic/internship review.
- **License Status (`UNDECIDED`):** No open-source `LICENSE` file has been added pending formal internship intellectual property clearance and third-party market data licensing review.
- **Protected Frozen Artifacts Preserved:**
  - `backend/app/data/evaluation_baseline.json` remains byte-identical to its frozen verification baseline.
  - `architecture_freeze_manifest.json` remains unmodified at repository root so local integrity checks via `scripts/verify_architecture_freeze.py` operate deterministically.
