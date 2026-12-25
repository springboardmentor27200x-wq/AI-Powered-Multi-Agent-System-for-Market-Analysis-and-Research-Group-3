# EquityLens — System Architecture

**Release Candidate:** `equitylens-v1.0.0-rc1`  
**Protected Baseline Referenced:** `equitylens-phase5a1.1-baseline-2026-12-23`

---

## 1. Architectural Overview

EquityLens separates **deterministic financial/quantitative computation**, **AI narrative synthesis**, **relational evidence persistence**, and **React UI presentation**:

- **Frontend (`frontend/src/`):** React 19 + Vite single-page application using relative `/api/v1` HTTP calls with `credentials: 'include'`, `X-CSRF-Token` headers on mutations, `AuthProvider` -> `StockProvider` -> `CopilotProvider` context hierarchy, and sequence-number (`*SeqRef`) guards preventing out-of-order race overwrites.
- **Backend (`backend/app/`):** FastAPI (`main.py`, `api/router.py`) mounting 18 route modules (`health`, `auth`, `demo`, `admin`, `market_intelligence`, `stocks`, `market_data`, `documents`, `news`, `refresh`, `sources`, `search_history`, `watchlist`, `assistant`, `agents`, `workflows`, plus deps).
- **Lifespan & Readiness:** On startup (`backend/app/main.py`), FastAPI enforces `validate_production_security()` (production mode), runs `verify_database_schema()` against PostgreSQL (`0012_password_reset_tokens`), hydrates `gemini_quota_manager` from `provider_usage_logs`, reconciles interrupted workflows, starts `password_recovery_dispatcher`, and starts `HybridScheduler` when enabled and schema-compatible.

---

## 2. Data Ingestion & Validation Pipeline

1. **Company Selection & Search (`stock_search.py`, `stocks.py`):** Maps queries against `backend/app/data/nse_bse_symbols.json` (`54` curated NSE/BSE securities & indices) and validated ticker/exchange lookups without creating duplicate `search_history` entries (`search_action_id` idempotency).
2. **Parallel Collectors (`data_service.py`):** Coordinates `market_data_collector.py`, `financial_statement_collector.py`, `news_collector.py`, and `document_collector.py` using per-stock `threading.Lock` objects, manual refresh cooldowns, per-user rate limits, and independent DB sessions per collector.
3. **Data Integrity Gates:**
   - **OHLCV Validation (`MarketDataValidator`):** Strips duplicate dates and NaNs; enforces strictly positive prices, non-negative volume, `High >= max(Open, Close, Low)`, and `Low <= min(Open, Close, High)`.
   - **News Deduplication (`news_collector.py` / `news_agent.py`):** Enforces `(stock_id, content_hash)` and `(stock_id, story_fingerprint)` unique constraints and filters out social/off-topic/outdated entries (> 90 days).
   - **Restricted Disclosure Transparency (`document_collector.py`):** Exchange portals protected by anti-bot/session gates are marked `RESTRICTED` explicitly without bypass attempts.

---

## 3. Four Specialist Agents & Deterministic Contracts

| Agent | Module | Methodology Key | Core Deterministic Computations |
|---|---|---|---|
| **Fundamental** | `backend/app/services/agents/fundamental_agent.py` | `fund-v5-wave-d` | Filters compatible statement rows (`VALID`, matching basis/currency/unit); aggregates 4 discrete consecutive quarters for TTM income flows while preserving closing balance-sheet points; computes margins, ROE/ROA, D/E, Current Ratio, YoY growth, P/E, P/B, and deterministic `score_100` (`STRONG`/`NEUTRAL`/`WEAK`/`INSUFFICIENT_DATA`). |
| **Technical** | `backend/app/services/agents/technical_agent.py` | `tech-v4-wave-c` | Requires >= 20 valid sessions; uses corporate-action `adj_close` (disclosed raw fallback) to calculate SMA 20/50/200, EMA 12/26, MACD `(12, 26, 9)`, Wilder RSI 14, 20-return annualized volatility, 50-day resistance/support, floor pivots (`P, R1, S1`), and cross signals. |
| **News & Sentiment** | `backend/app/services/agents/news_agent.py` | `news-v4-wave-c` | Clusters/deduplicates stored news headlines/excerpts (never full copyrighted articles), restricts recency (90 days), excludes `SOCIAL_MEDIA`/quote stubs, computes time-weighted sentiment composite in `[-1.0, +1.0]`. |
| **Risk** | `backend/app/services/agents/risk_agent.py` | `risk-v5-wave-d` | Requires >= 21 sessions (20 returns); computes annualized & 20-day volatility, period/52w Max Drawdown & Current Drawdown, zero-floored 95% Parametric & Empirical VaR, deterministic cross-agent divergences, and composite risk score `10–95`. |

**Critical Trust Rule:** Deterministic Python outputs (`calculated_metrics`, verdicts, peer signals) are computed *before* Gemini runs. Gemini receives bounded structured payloads strictly for readable synthesis and cannot override deterministic scores or risk numbers.

---

## 4. LangGraph Supervisor Topology (`orchestration/graph.py`)

```mermaid
flowchart LR
    S(["START"]) --> Init["initialize_workflow"]
    Init --> Val["validate_request"]
    Val -->|valid| Prep["prepare_data"]
    Val -->|invalid| Fail["fail_workflow"]
    Prep --> Snap["capture_shared_snapshot (REPEATABLE READ)"]
    Snap -->|INSUFFICIENT_ALL_DATA| Conf["conflict_detection"]
    Snap -->|eligible| Par["Parallel Fan-Out: Fundamental, Technical, News Sentiment"]
    Par --> Join["specialist_join"]
    Join -->|at least 1 upstream ok| Risk["risk_analysis (uses WorkflowState peer contracts)"]
    Join -->|all failed| Fail
    Risk --> Conf
    Conf --> Synth["supervisor_synthesis (Gemini / Deterministic Fallback)"]
    Synth --> VRep["validate_report (<= 1 deterministic repair)"]
    VRep --> Pers["persist_report (PostgreSQL JSONB + Cleanup)"]
    Pers --> E(["END"])
    Fail --> E
```

- **Shared Evidence Snapshot (`REPEATABLE READ`):** `capture_shared_snapshot` captures one consistent transaction snapshot (`workflow_input_snapshot_id` + per-agent SHA-256 fingerprints) before specialist fan-out.
- **No Redundant Execution:** `risk_analysis_node` reads upstream peer signals directly from `WorkflowState` without re-running peer agents.
- **Deadline & Concurrency Bounds:** Enforces `WORKFLOW_DEADLINE_SECONDS = 180.0`, `MAX_CONCURRENT_WORKFLOWS_PER_USER = 2`, and shared `GEMINI_CONCURRENCY_SEMAPHORE = BoundedSemaphore(2)`.

---

## 5. Caching, Historical Immutability & Workflow Resolution

- **Read-Only `GET /api/v1/research/workflows/resolve`:** Returns `IN_FLIGHT_RECONNECTED`, `CACHED_VALID`, `CACHE_STALE`, `NEEDS_INITIATION`, `MANUAL_REQUIRED`, or `CONCURRENCY_LIMITED` without creating rows or calling Gemini.
- **CSRF-Protected `POST /api/v1/research/workflows`:** Re-verifies eligibility under `_RESOLVE_WORKFLOW_LOCK`, enforces `(user_id, idempotency_key)` uniqueness, and preserves historical reports (`consolidated_report` JSONB) immutably (`ResearchHistory`, `CompareReports`, and `GET /{workflow_id}/download` ReportLab PDF export never trigger recomputation).
- **Agent-Specific Input Fingerprints:** Specialist `AgentResult` caches invalidate automatically only when the specific SHA-256 input fingerprint, `analysis_period`, or `methodology_version` changes.

---

## 6. Context-Aware Copilot Architecture (`backend/app/services/assistant/`)

- **Intent Router (`intent_router.py`):** Classifies queries across glossary/education, workspace navigation, metric lookups, specialist/report explanations, comparisons, and recent news.
- **Zero-Token Fast Paths (`tools.py`):** Educational definitions, navigation guidance, persisted metric/report comparisons, and historical lookups execute deterministically in ~20–30 ms without calling Gemini.
- **Untrusted Context Handling:** Client-supplied `stock_id`, `workflow_id`, `result_id`, and `analysis_period` hints are re-validated for user ownership on the server; scraped external evidence is fenced with `<untrusted_external_evidence>` and sanitized (`scrub_sensitive_text`).

---

## 7. Architectural Constraints

- Single ASGI worker (`UVICORN_WORKERS=1`, `--workers 1`, single replica, no `--reload` in operation) is **mandatory** because rate limiters, per-stock ingestion locks, `GEMINI_CONCURRENCY_SEMAPHORE`, workflow snapshot registries, and the password recovery dispatch queue reside in process memory.
- Scaling beyond one process requires externalizing locks, rate limiters, queues, and scheduler execution to distributed infrastructure (deferred out of scope).
