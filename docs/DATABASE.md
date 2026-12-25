# EquityLens — PostgreSQL Database Design & Schema Reference

**Database Engine:** PostgreSQL (`15+` recommended; verified on PostgreSQL `19`)  
**ORM & Migration Tooling:** SQLAlchemy `2.1.9` + Alembic `1.20.1`  
**Current Schema Revision:** `0012_password_reset_tokens` (`21` application tables + `alembic_version`)  
**Timestamp Standard:** Strict UTC (`DateTime(timezone=True)`) across all models (`backend/app/db/models.py`)

---

## 1. Entity Relationship Overview

```mermaid
erDiagram
    users ||--o{ user_sessions : "owns"
    users ||--o{ password_reset_tokens : "requests"
    users ||--o{ login_history : "logs"
    users ||--o{ search_history : "performs"
    users ||--o{ workspace_selection_events : "triggers"
    users ||--o{ watchlist_items : "saves"
    users ||--o{ research_tasks : "initiates"
    users ||--o{ workflow_executions : "owns"
    users ||--o{ assistant_conversations : "opens"
    users ||--o{ assistant_messages : "sends"

    stocks ||--o{ market_prices : "records OHLCV"
    stocks ||--o{ financial_documents : "discloses"
    stocks ||--o{ financial_metrics : "reports"
    stocks ||--o{ financial_news : "mentions"
    stocks ||--o{ ingestion_jobs : "collects"
    stocks ||--o{ watchlist_items : "referenced in"
    stocks ||--o{ research_tasks : "analyzed by"
    stocks ||--o{ agent_results : "evaluated in"
    stocks ||--o{ workflow_executions : "researched by"

    research_tasks ||--o{ agent_results : "groups"
    research_tasks ||--o{ workflow_executions : "tracks"
    assistant_conversations ||--o{ assistant_messages : "contains"
```

---

## 2. Table Inventory (Generated from `backend/app/db/models.py`)

### 2.1 Authentication, Sessions & Security Governance

| Table | Primary Key | Key Foreign Keys & Unique Constraints | Purpose |
|---|---|---|---|
| `users` | `id` (Integer PK) | `email` (`UNIQUE`), `last_selected_stock_id -> stocks.id (SET NULL)` | User accounts (`USER` / `ADMIN`), Argon2id `password_hash`, active status, active workspace selection |
| `user_sessions` | `id` (BigInteger PK) | `user_id -> users.id (CASCADE)`, `token_hash` (`UNIQUE` SHA-256) | Server-side opaque sessions backing HttpOnly cookies & `csrf_token` |
| `password_reset_tokens` | `id` (BigInteger PK) | `user_id -> users.id (CASCADE)`, `token_hash` (`UNIQUE`, `uq_password_reset_tokens_token_hash`) | Single-use expiring (`used_at`, `revoked_at`, `expires_at`) password recovery tokens |
| `login_history` | `id` (BigInteger PK) | `user_id -> users.id (SET NULL)` | Login telemetry (`SUCCESS`, `FAILED`, `RATE_LIMITED`, `INACTIVE`) |
| `demo_requests` | `id` (Integer PK) | Indexed `email`, `created_at` | Public demo scheduling submissions & admin review status |

### 2.2 Master Equities, Market Data, Financials, News & Ingestion

| Table | Primary Key | Key Foreign Keys & Unique Constraints | Purpose |
|---|---|---|---|
| `stocks` | `id` (Integer PK) | `UNIQUE(ticker, exchange)` (`uq_stock_ticker_exchange`), `instrument_type` (`EQUITY`/`INDEX`) | Master NSE/BSE stocks & benchmarks (`RELIANCE`, `TCS`, `INFY`, `NIFTY 50`, etc.) |
| `market_prices` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)`, `UNIQUE(stock_id, date)` | Validated daily OHLCV + `adj_close` bars + `retrieved_at` freshness metadata |
| `financial_documents` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)`, `UNIQUE(stock_id, source_url)` | Corporate filings, IR PDFs, exchange disclosures, and explicit `extraction_status` (`RESTRICTED`, etc.) |
| `financial_metrics` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)`, `UNIQUE(stock_id, metric_name, period_end, period_type, reporting_basis)` | Normalized quarterly/annual metrics with `currency`, `unit`, `reporting_basis`, and `validation_status` |
| `financial_news` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)`, `UNIQUE(stock_id, content_hash)`, `UNIQUE(stock_id, story_fingerprint)` | Deduplicated company news headlines & excerpts with publication/retrieval UTC timestamps |
| `data_sources` | `id` (Integer PK) | `name` (`UNIQUE`), `last_stock_id -> stocks.id (SET NULL)` | Collector availability (`AVAILABLE`, `RESTRICTED`), global `record_count`, and retrieval timestamps |
| `ingestion_jobs` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)` | Collector execution audit log (`records_ingested`, `records_skipped`, sanitized `error_details`) |

### 2.3 Workspace Activity, Multi-Agent Research & Copilot

| Table | Primary Key | Key Foreign Keys & Unique Constraints | Purpose |
|---|---|---|---|
| `search_history` | `id` (BigInteger PK) | `user_id -> users.id (SET NULL)`, `stock_id -> stocks.id (SET NULL)`, `UNIQUE(user_id, search_action_id)` | Idempotent user search actions (`FOUND`, `NOT_FOUND`, `SELECTED`, `FAILED`) |
| `workspace_selection_events` | `id` (BigInteger PK) | `user_id -> users.id (SET NULL)`, `stock_id -> stocks.id (CASCADE)` | Tracks active workspace switches (`STOCK_EXPLORER`, `WATCHLIST`, `QUICK_SELECT`) |
| `watchlist_items` | `id` (Integer PK) | `user_id -> users.id (CASCADE)`, `stock_id -> stocks.id (CASCADE)`, `UNIQUE(user_id, stock_id)` | Per-user personal stock watchlist without triggering research runs |
| `research_tasks` | `id` (Integer PK) | `stock_id -> stocks.id (CASCADE)`, `user_id -> users.id (SET NULL)` | Parent task record uniting standalone or comprehensive multi-agent executions |
| `agent_results` | `id` (Integer PK) | `research_task_id -> research_tasks.id (CASCADE)`, `stock_id -> stocks.id (CASCADE)` | Versioned individual agent outputs (`input_version`, `methodology_version`, metrics, sources, limitations) |
| `workflow_executions` | `id` (Integer PK) | `workflow_id` (`UNIQUE`), `research_task_id -> research_tasks.id (CASCADE)`, `user_id -> users.id (SET NULL)`, `stock_id -> stocks.id (CASCADE)`, `UNIQUE(user_id, idempotency_key)` | Immutable comprehensive LangGraph execution telemetry, `consolidated_report` JSONB (`is_report_persisted`), node timings, and conflict outputs |
| `assistant_conversations` | `id` (Integer PK) | `conversation_uid` (`UNIQUE`), `user_id -> users.id (CASCADE)`, `stock_id -> stocks.id (SET NULL)` | User-scoped Copilot conversation threads |
| `assistant_messages` | `id` (BigInteger PK) | `conversation_id -> assistant_conversations.id (CASCADE)`, `user_id -> users.id (CASCADE)`, `UNIQUE(conversation_id, user_id, role, request_idempotency_key)` | Grounded user/assistant turns storing resolved intent, `context_snapshot`, and `evidence_references` JSONB |
| `provider_usage_logs` | `id` (BigInteger PK) | Indexed `(provider_name, created_at)` | Non-PII Gemini & external API telemetry (`latency_ms`, token counts, HTTP status) powering quota hydration & governance |

---

## 3. User Ownership & Multi-User Isolation

- Market master data (`stocks`, `market_prices`, `financial_documents`, `financial_metrics`, `financial_news`) is shared across the platform by `stock_id`.
- User-owned research, sessions, resets, watchlists, searches, workflows, reports, and Copilot threads (`user_id`) are **strictly isolated** server-side via authenticated `current_user.id` dependencies (`403` / `404` on cross-user access), eliminating earlier global `_active_stock_id` state.

---

## 4. Alembic Migration History (`0001`–`0012`)

| Revision | Purpose |
|---|---|
| `0001_baseline_existing_schema` | Non-destructive baseline capturing original 10 core tables |
| `0002_phase0_auth_demo_and_ownership` | Added `users`, `user_sessions`, `login_history`, `demo_requests`, and `user_id` ownership columns |
| `0003_search_action_idempotency` | Added `search_action_id` and `uq_search_history_user_action` |
| `0004_wave_a_freshness_and_news_dedup` | Added `input_version`, `methodology_version`, `story_fingerprint` deduplication constraints |
| `0005_wave_c_reliability` | Added financial basis/currency/validation columns and job reliability fields |
| `0006_milestone3_langgraph_workflows` | Added `workflow_executions` JSONB tracking & workflow execution persistence |
| `0007_m3_report_grounding` | Added grounding, `is_report_persisted`, `validation_telemetry`, and timestamp columns |
| `0008_user_watchlist` | Added `watchlist_items` with unique `(user_id, stock_id)` |
| `0009_assistant_copilot` | Added `assistant_conversations` and `assistant_messages` |
| `0010_market_instrument_types` | Added `instrument_type` (`EQUITY`/`INDEX`) and `workspace_selection_events` |
| `0011_phase4_governance_and_indexes` | Added `provider_usage_logs` and admin analytics B-tree indexes |
| `0012_password_reset_tokens` | Added `password_reset_tokens` (`id`, `user_id`, `token_hash` unique constraint, expiry/use/revoke indexes) |

**Migration Governance Policy (`W1-DB-01` & `Phase 5B.2R`):** Implicit `Base.metadata.create_all()` startup execution is disabled for non-test databases (`allow_create_all=False`). All operational schema changes run strictly through non-destructive `alembic upgrade` revisions executed under controlled maintenance (`equitylens_migrator`) after capturing a verified custom-format `pg_dump` backup.

---

## 5. Role Isolation, Backup Policy & Recovery Boundaries

- **Operational vs. Test Role Isolation:** `equitylens_app` holds strictly non-owner runtime DML privileges on `stock_analyst`; `equitylens_test` holds zero `CONNECT` or `PUBLIC` privileges on `stock_analyst` and operates solely inside administrator-precreated `stock_analyst_test` and `stock_analyst_w3_mig_test`.
- **Mandatory Fresh Database Backups:** Capture timestamped custom-format `pg_dump` backups outside Git in restricted recovery directories **before** destructive verification phases, schema migrations, or data repairs. Never treat a source `.zip` archive or row-count JSON snapshot as a substitute for a database dump.
- **Restore Rehearsals & Checksums:** Every critical backup requires SHA-256 verification, `pg_restore --list` verification, and disposable restore rehearsal into a uniquely named verification database (confirming table counts, primary/foreign keys, sequences, and data fingerprints).
- **Cluster Role Preservation Note:** `pg_dump` database dumps preserve schema and table data, **not** cluster-level `CREATE ROLE` definitions or cross-database `GRANT`/`REVOKE` ACLs. Recreate `equitylens_migrator`, `equitylens_app`, `equitylens_test`, and `REVOKE ... FROM PUBLIC` safeguards separately during disaster recovery.
- **RPO / RTO Limitations:** Without `archive_mode = on` continuous WAL archiving + base backups, point-in-time recovery (PITR) is unavailable. Effective **RPO** equals the time elapsed since the last verified `pg_dump` backup; **RTO** for single-node local restore + `alembic` verification is minutes once owner approval is granted.
