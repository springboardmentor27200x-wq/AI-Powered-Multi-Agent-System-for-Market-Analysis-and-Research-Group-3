# Milestone 4 — Dashboard, evaluation, and deployment

## Delivery status

| Requirement | Status | Evidence |
|---|---|---|
| React dashboard and company search | Implemented | Dashboard uses the authenticated stock-search and supervised-research APIs. |
| User registration, password protection, and JWT authentication | Implemented | PBKDF2 password hashes, signed seven-day JWT cookies, HTTP-only cookie settings, and server-side token revocation. |
| Provider-data quality checks | Implemented | Duplicate dates, invalid closes, missing OHLC/volume, and inconsistent OHLC values are filtered or reported as warnings. |
| Price, financial, news, and risk views | Implemented | Research output is rendered by the dashboard and consolidated report. |
| Saved stocks and research history | Implemented | User-owned API routes, persistence, and history UI are present. |
| Markdown and PDF export | Implemented | Markdown download and browser print-to-PDF are available. |
| Calculation and failure testing | Implemented | Backend tests cover indicator calculations, ratios, reports, provider failures, and retry recovery. |
| Citation checks | Partial | Integration tests check HTTPS source links and saved source records. Automated checks do not prove that an external article is still available or supports every statement. |
| Request timing | Partial | API responses expose backend duration in `Server-Timing`; no load test or aggregate median/p95 has been recorded. |
| Per-task cost measurement | Partial | No LLM is used (local deterministic agents were selected), so model API cost is zero; provider, hosting, and database costs are not measured. |
| PostgreSQL and deployment configuration | Prepared | Docker Compose remains configured for local use; Render instructions now cover Static Site, Docker Web Service, PostgreSQL, environment variables, and health checks. |
| Public HTTPS deployment | Not performed | Render account access is unavailable here. Free Render PostgreSQL expires after 30 days, so this is not durable free production storage. Docker is not installed here to validate the local Compose stack. |

## Requirements still incomplete

- **LLM-backed planning and report generation:** The graph uses LangGraph and
  structured deterministic analysis, but no tool-calling LLM is configured.
  The local deterministic option was selected; reports must not be presented
  as LLM-generated.
- **Peer comparison and market/period preferences:** The app reports sourced
  sector/industry classifications, but does not compare peers or let a user
  select a market/analysis period. Price history is fixed to one year.
- **Official announcements and citation correctness:** News is retrieved from
  Yahoo Finance with a Google News RSS fallback. The app preserves source
  links and dates but does not independently validate official status or
  whether each source supports each factual claim.
- **Evaluation and deployment:** Request timing is available, but no measured
  benchmark, aggregate task-completion/cost report, browser E2E suite, or
  public deployment is provided. Render free PostgreSQL is temporary and has
  no backups; durable hosted PostgreSQL, backups, and monitoring remain
  deployment work.

## Validation evidence

Run the backend suite from `backend/`:

```powershell
python -m pytest -q
```

Latest local run: **53 passed**.

The suite includes hand-calculated expected values for moving averages,
RSI/MACD, volatility, drawdown, VaR, Sharpe ratio, and financial ratios. API
tests cover report persistence and ownership, source links, saved-stock
isolation, database health, CORS allow/deny behavior, provider failures, and
bounded agent retry recovery.

The frontend production bundle is built with:

```powershell
Set-Location frontend
npm run build
```

## Measuring an authenticated request

Use the browser network panel or save response headers while calling
`POST /api/research`. The `Server-Timing` duration measures backend handling
only (including the market-data provider and database work); it excludes
network transit and browser rendering. Capture repeated requests and report
the sample count, median, and p95 rather than treating one run as a performance
baseline. Provider availability, network conditions, and ticker coverage can
significantly affect results.

The project has no paid model/API calls, so its direct metered model cost per
research task is zero. This does **not** mean total operating cost is zero:
hosting, managed PostgreSQL, TLS, logging, and any provider charges or policy
changes are outside application-level accounting and must be priced for the
chosen deployment.

## Known limitations and next steps

- Yahoo Finance and Google News are third-party sources; availability, rate
  limits, licensing, and response formats can change.
- Source links are preserved and checked for expected secure URL format, but
  the application does not independently verify each claim against the linked
  article or guarantee ongoing link availability.
- Latency is exposed per HTTP response, but aggregate dashboards, load tests,
  and per-deployment infrastructure cost reporting are not configured.
- The Compose stack uses HTTP locally. A production deployment must provide
  HTTPS termination, enable `COOKIE_SECURE=true`, set trusted CORS origins,
  supply secrets outside source control, and configure backups/monitoring for
  PostgreSQL.
- Select a hosting provider, domain, and managed PostgreSQL service before
  executing a public deployment. Do not copy `.env` secrets into source
  control.

Potential follow-up work includes a licensed market-data provider, durable
provider caching and rate-limit handling, source-content/claim evaluation,
load testing, aggregate telemetry, database backup automation, and
provider-specific HTTPS deployment configuration.
