# EquityLens — Evaluation Methodology, Verification Coverage & KPI Reference

**Release Candidate Verified:** `equitylens-v1.0.0-rc1`  
**Important Truthfulness Notice:** Automated test pass rates confirm software determinism, schema compliance, security boundaries, and mathematical formula accuracy against independent reference checks — they do **not** certify 100% AI factual accuracy, market prediction capability, investment return guarantees, or human financial comprehension.

---

## 1. Automated Verification Summary

| Verification Suite | Scope & Isolation Target | Latest Result | Notes |
|---|---|---|---|
| **Backend Pytest Regression (`backend/tests/`)** | Auth/isolation, search idempotency, Wave A–D analytical safeguards, LangGraph grounding/persistence, PDF export, Watchlist, Copilot, Market Intelligence, Phase 4 governance, Phase 5A.1–5A.4B Wave 3 hardening, and `10` DB isolation guard tests against `stock_analyst_test` (`equitylens_test`) | **`122 / 122` PASSED** (`0` failed, `0` skipped) | Uses deterministic DB fixtures & mocked provider faults where appropriate |
| **Browser Acceptance (External Playwright Suite)** | Legacy UI (`28/28`), Mailpit password recovery (`13/13`), Wave 2 financial literacy/explorer (`7/7`), Wave 3 error recovery & `320px..1440px` responsive (`5/5`) against `stock_analyst_test` | **`53 / 53` PASSED** (`0` console/page errors, `0` unexpected `5xx`) | Interactive browser walkthrough with real owner credentials on operational `stock_analyst` remains `NOT VERIFIED` |
| **Independent Analytical Evaluation (`backend/tests/evaluation_runner.py`)** | `33` deterministic checks across Fundamental, Technical, Risk, Workflow reliability, and AI safety/grounding using `evaluation_runner.py` in isolated scratch dir | **`33 / 33` PASSED** (`evaluation_baseline.json` unchanged) | Verifies exact formula parity (`max_abs_diff = 0.0` / tolerance bounds) |
| **Frontend Lint & Build (`oxlint` + `vite build`)** | Static rules & Vite production compilation (`2202` modules) | **`0` errors**, build succeeded (`1.64s`) | `91` pre-existing non-blocking lint warnings retained untouched |

---

## 2. Independent Analytical Verification Scope (`33` Checks)

- **Fundamental (`evaluation_runner.py`):** Independently recomputes Gross/Operating/Net Margins, ROE, ROA, Debt-to-Equity, Current Ratio, YoY Revenue & Net Income growth, and P/E from discrete 4-quarter TTM & closing/average balance-sheet fixtures.
- **Technical:** Independently verifies SMA 20/50/200, EMA 12/26, MACD line/signal, Wilder's RSI(14), 20-day annualized volatility ($\times\sqrt{252}$), and 50-day resistance/support.
- **Risk:** Independently verifies annualized volatility, 20d volatility, Max Drawdown %, zero-floored 95% Daily Parametric VaR, and Empirical 5th-percentile VaR.
- **Workflow & AI Grounding:** Verifies `REPEATABLE READ` snapshot capture, non-redundant peer signals, immutable report persistence, deterministic repair handling, PII scrubbing (`EMAIL`, `PAN_ID`, synthetic key stripping), and prompt/citation grounding.

---

## 3. Admin Console Analytics & KPI Definitions (`admin_analytics_service.py`)

| KPI Category | Tracked Signals | Data Source |
|---|---|---|
| **Operational Health & Integrity** | Schema compatibility (`verify_database_schema()`), table row counts, `source_freshness`, instrument-type isolation, missing/legacy document checks | PostgreSQL + `db_health_service.py` |
| **Agent & Workflow Analytics** | Workflow completion/partial/failure counts, average/p95 duration, specialist cache hit rates, persisted report ratio, Gemini vs deterministic fallback rates | `workflow_executions`, `agent_results` |
| **Copilot Telemetry** | Total conversations/turns, resolved intent breakdown, zero-token deterministic fast-path share (`~23–29 ms` local baseline), fallback/unsupported rates | `assistant_conversations`, `assistant_messages` |
| **Provider Governance & Quotas** | Daily/minute Gemini RPM (`15`), RPD (`500`), daily token ceiling (`500,000`), HTTP status & error breakdowns, kill-switch states | `provider_usage_logs` + `config.py` |
| **Evaluation Baseline Status** | Reads `backend/app/data/evaluation_baseline.json` (honestly degrades to `NOT_MEASURED` if missing) | `GET /api/v1/admin/analytics/evaluation` |

---

## 4. Pending Human Comprehension Evaluation (`NOT VERIFIED`)

Automated browser suites confirm DOM rendering, math outputs, keyboard accessibility, and zero viewport overflow — they **do not** establish human customer understanding. A structured **5-task owner-led formative study checklist** covers:
1. Investment Explorer budget contribution vs returns and affordability ≠ suitability.
2. Fundamental `MetricCard` Level 2 summary, keyboard Level 3 details, and `"Not Available"` ≠ `0`.
3. News Sentiment scope limits and non-predictive nature.
4. Risk guide score interpretation, worked `₹10,000` peak-to-trough drawdown example, and 95% VaR limits.
5. Comprehensive Research `"Start Here"` orientation and navigation to Evidence & Limitations.

This remains **`NOT VERIFIED`** until completed with real human participants.
