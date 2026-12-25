# EquityLens — Release Notes

**Current Release Candidate:** `equitylens-v1.0.0-rc1` *(Release candidate identifier only; not a live deployment or Git tag)*  
**Protected Baseline Referenced:** `equitylens-phase5a1.1-baseline-2026-12-23`  
**Database Revision:** `0012_password_reset_tokens`

---

## 1. Milestone Progression Summary

- **Milestone 1 — Data Foundation & UI:** NSE/BSE 54-symbol search, OHLCV market data collector with 6 integrity validation rules, IR document scraping, SHA-256 deduplicated financial news, PostgreSQL persistence, and React + TradingView Lightweight Charts UI.
- **Milestone 2 — Four Specialists, Multi-User Isolation & Stabilization (Phase 0 + Waves A–D):**
  - Implemented Fundamental (`fund-v5-wave-d`), Technical (`tech-v4-wave-c`), News & Sentiment (`news-v4-wave-c`), and Risk (`risk-v5-wave-d`) agents with deterministic peer signals, TTM quarterly aggregation, corporate-action adjusted technicals, and conservative news deduplication.
  - Added Argon2id authentication, server-side HttpOnly sessions, strict user ownership isolation, RBAC Admin Dashboard, and Gemini Pydantic output validation + timeout fallbacks.
- **Milestone 3 — LangGraph Supervisor & Immutable Report Repository:**
  - Built compiled LangGraph `StateGraph` coordinating `REPEATABLE READ` shared snapshots, parallel 3-specialist fan-out, synchronized Risk barrier, grounded Supervisor synthesis, schema validation/repair, JSONB consolidated reports, and ReportLab PDF export.
- **Final Sprints Phases 2–5A.4C — Enterprise Product, Hardening & Operational Migration:**
  - Added Personal Watchlist, Execution Observatory, Evidence Quality Centre, Context-Aware Research Copilot (deterministic fast paths + Gemini fallback), Market Overview & Stock/Report Comparisons, Admin Analytics/Governance/Evaluation (`33/33` deterministic checks), Forgot/Reset/Change Password (`0012_password_reset_tokens`), Customer Literacy UI (`39` topics + Investment Explorer), single-worker safeguards, and reconciled `stock_analyst` cleanly at `0012_password_reset_tokens`.

---

## 2. Phase 5B.1 & 5B.2 Repository Cleanup Summary (2026-12-25)

1. **Controlled External Archival (`phase_5b2_archive_manifest.json`):** Archived `34` historical milestone reports, Windows `- Copy.md` duplicates, sample PDF/Markdown outputs, and `backups/stock_analyst_pre_phase0.sql` (into owner-restricted SQL recovery storage) plus `10` pre-consolidation raw documentation backups (`44` SHA-256 verified entries total).
2. **Evaluation Runner Portability (`PORT-01` in `phase_5b2_architecture_exceptions.md`):** Removed hardcoded developer-specific filesystem path in `backend/tests/evaluation_runner.py`, added cross-platform temp/env scratch path resolution (`--scratch-dir`, `--cleanup`), and ensured `evaluation_baseline.json` is never overwritten unless explicitly requested (`--update-baseline`).
3. **Documentation Consolidation & `.gitignore` Policy:** Rewrote `README.md` and consolidated technical documentation into `docs/{ARCHITECTURE,DATABASE,REQUIREMENTS,EVALUATION,SECURITY,DEPLOYMENT,RELEASE_NOTES}.md`; hardened `.gitignore` to exclude `.env`, caches, builds, logs, QA/screenshots, and DB dumps without blocking future migration `.sql` scripts or essential `.json`/`.example` files.
4. **Incident Recovery & Permanent Test/DB Isolation (`Phase 5B.2R`):** Restored `stock_analyst` from `stock_analyst_pre_5a4c.dump` (acknowledging `72` unrecoverable net post-backup rows), migrated to `0012_password_reset_tokens`, invalidated restored sessions, provisioned non-superuser PostgreSQL roles (`equitylens_migrator`, `equitylens_app`, `equitylens_test`), eliminated operational DSN/superuser fallbacks in test runners, verified `12/12` DB privilege isolation checks, and captured a restore-verified post-recovery backup.
5. **Zero Regression Impact:** Preserved all application source (`backend/app/**`, `frontend/src/**`), migrations (`0001`–`0012`), analytical formulas, `evaluation_baseline.json`, and prior exception ledgers unchanged.

---

## 3. Current Verification Status & Open Limitations

- **Verified:** Backend pytest (`122/122` on `stock_analyst_test` under restricted `equitylens_test`), combined isolated browser Playwright suites (`53/53` cleanly on final pass following an earlier `INV-TERM` timing glitch), independent analytical evaluation (`33/33` in isolated scratch workspace with zero baseline drift), `oxlint` (`0` errors) + `vite build`, operational migration `0012_password_reset_tokens`, `12/12` PostgreSQL role-isolation checks, and single-worker `/health` + `/ready` probes (`equitylens_app`).
- **Explicitly `NOT VERIFIED` / Deferred:**
  - Interactive authenticated UI smoke walkthrough against operational `stock_analyst` using existing owner passwords (`RC-OPS-04`).
  - Five-task human participant customer comprehension study.
  - External SMTP inbox delivery, production HTTPS/TLS proxy deployment, Dockerization, CI/CD setup, and formal Git/GitHub licensing decision.
  - `HARD-09` public signup `409 Conflict` behavior (`DEFERRED WITH JUSTIFICATION` while `PUBLIC_REGISTRATION_ENABLED=true`).
