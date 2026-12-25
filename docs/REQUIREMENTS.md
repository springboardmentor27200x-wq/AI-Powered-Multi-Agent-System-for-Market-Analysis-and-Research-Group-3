# EquityLens — Functional & Non-Functional Requirements

**Project Title:** Multi-Agent Stock Research Analyst (**EquityLens**)  
**Release Candidate Baseline:** `equitylens-v1.0.0-rc1`

---

## 1. Functional Requirements & Implementation Status

| Domain | Requirement Summary | Status |
|---|---|---|
| **Public Website & Access** | Enterprise financial intelligence landing page, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/demo`, `/privacy`, `/terms` | **Implemented & Verified** (Isolated `13/13` Mailpit E2E + backend pytest) |
| **Security & Isolation** | Argon2id password hashing, HttpOnly opaque sessions, `Origin`/`Referer` + `X-CSRF-Token`, RBAC `/admin/*`, strict `user_id` ownership isolation | **Implemented & Verified** |
| **Stock Search & Selection** | NSE/BSE 54-symbol & dynamic security search, single active company per user context, idempotent `search_history` (`FOUND`/`NOT_FOUND`/`SELECTED`), `QUICK_SELECT` without search-log pollution | **Implemented & Verified** |
| **Market Data & Charting** | Historical OHLCV (`1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`), 6 integrity validation gates, TradingView Lightweight Charts v5 with SMA 20/50/200 & volume overlays, explicit coverage disclaimers | **Implemented & Verified** |
| **Financial Documents & News** | Official IR PDFs/links, exchange portal status disclosure (`RESTRICTED` without CAPTCHA bypass), deduplicated RSS/Yahoo financial news with 90-day recency filters | **Implemented & Verified** |
| **Specialist Agents** | Four independent analytical workbenches (Fundamental, Technical, News Sentiment, Risk) combining deterministic Python calculations, snapshot caching, and bounded Gemini explanations | **Implemented & Verified** (`33/33` deterministic eval checks) |
| **Comprehensive Multi-Agent Research** | Compiled LangGraph `StateGraph` supervisor (`REPEATABLE READ` snapshot, parallel 3 specialists -> join -> Risk -> synthesis -> schema validation -> JSONB persistence -> ReportLab PDF export) | **Implemented & Verified** |
| **Watchlist & Comparisons** | Persistent PostgreSQL user watchlist, two-report delta comparison (`CompareReports`), common-date normalized two-stock & benchmark comparison (`CompareStocks`) | **Implemented & Verified** |
| **Customer Financial Literacy & Investment Explorer** | 39 plain-English educational topics (3-level `MetricCard` progressive disclosure) + zero-API client-side monthly SIP/lump-sum Investment Explorer with affordability-vs-suitability framing | **Implemented** (UI verified `7/7` automated; **Human comprehension `NOT VERIFIED`**) |
| **Research Copilot** | Context-aware floating assistant capturing page, stock, workflow, and period; zero-token deterministic fast paths + grounded Gemini fallback; persisted conversation threads | **Implemented & Verified** |
| **Admin Console** | Operational telemetry, DB health diagnostics, workflow/report integrity registry, Agent & Copilot analytics, API quota governance, and evaluation baseline viewer | **Implemented & Verified** |

---

## 2. Non-Functional Requirements

- **Analytical Integrity:** Never fabricate financial values, substitute missing ratios with `0`, mix incompatible reporting bases/currencies silently, or let AI override deterministic calculations.
- **Reliability & Timeouts:** Bounded Gemini timeout (`15s`), retry count (`2`), semaphore concurrency (`2`), workflow deadline (`180s`), per-stock refresh locks/cooldowns, and automatic recovery to deterministic fallback outputs.
- **Database Safety:** Non-destructive Alembic schema migrations (`0001`–`0012`); zero `create_all()` DDL on operational databases; preserved historical research snapshots.
- **Accessibility & Responsive UI:** Keyboard-operable progressive disclosure panels, clear semantic error alerts with recovery controls, verified responsive layout across `320px`, `390px`, `768px`, and `1440px`.

---

## 3. Internship Milestone Mapping & Deferred Scope

| Milestone / Phase | Scope Delivered |
|---|---|
| **Milestone 1** | Foundation: NSE/BSE stock search, OHLCV ingestion + validation, IR docs, deduplicated news, PostgreSQL persistence, React shell & charts. |
| **Milestone 2** | Four specialized analytical agents, research persistence, Gemini integration, Phase 0 auth/ownership, and Wave A–D trust/math/AI stabilization. |
| **Milestone 3** | Compiled LangGraph multi-agent supervisor, `REPEATABLE READ` shared snapshot, grounded consolidated JSONB report repository, and ReportLab PDF export. |
| **Final Sprints (Phases 2–5A.4C)** | Personal Watchlist, Execution Observatory, Evidence Quality Centre, Research Copilot, Market Intelligence & Comparisons, Admin Analytics/Governance, Password Recovery, Customer Literacy UI, Technical Hardening (`0012`), and RC `equitylens-v1.0.0-rc1`. |
| **Phase 5B (Current Cleanup & Next Packaging)** | Phase 5B.1 audit & Phase 5B.2 cleanup/docs/portability complete; Git/GitHub publishing, Dockerization, CI/CD, production email relay, HTTPS proxy, and human comprehension study remain **deferred/pending**. |
