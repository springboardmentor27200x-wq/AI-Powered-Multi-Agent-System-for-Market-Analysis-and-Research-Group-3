# How to use this file

> Historical milestone notes. Use the [current setup](../README.md) and [live feed guide](providers.md) to run this version.

This is a slide-by-slide source for a PPT generator (Gamma, Marp, SlidesAI, Tome,
Beautiful.ai, Canva Docs). Rules baked into it so generated slides stay readable:

- `---` separates slides. Each block is one slide.
- One idea per slide, at most six short bullets, no dense tables in the body.
- Text under "Speaker notes" is for you, not for the slide — most generators either
  ignore it or move it to the notes pane.
- Do not let the generator add stock photography of handshakes or robots. Diagrams
  over decoration.

Suggested generator prompt: *"Professional technical project presentation, dark
navy and slate palette with a single blue accent, clean sans-serif, generous
whitespace, no stock photos, no clip art, 16:9."*

---

# Multi-Agent Stock Research Analyst

## Architecture and Milestone 1 Status

An AI research assistant that analyses a listed company from four independent
angles and returns one cited report.

*Project presentation · November 2026*

<!-- Speaker notes: 20 seconds. Name the one-line pitch, then move on. -->

---

# The problem

Researching one company means reconciling three kinds of evidence:

- **Prices** — trends, momentum, volatility
- **Financials** — growth, margins, debt, valuation
- **News** — events, sentiment, and what management actually announced

Each source has different units, currencies and update times, and most tools hide
their uncertainty. The result is confident-sounding opinion with no audit trail.

<!-- Speaker notes: Emphasise "audit trail" — that is the differentiator, not the AI. -->

---

# The idea: specialists, not one big prompt

Four agents, each with one job, coordinated by a supervisor.

- **Fundamental** — revenue, margins, debt, P/E, P/B, ROE
- **Technical** — SMA, EMA, RSI, MACD, volatility
- **News and sentiment** — events, announcements, source links
- **Risk** — drawdown, conflicting evidence, missing data

The supervisor plans, runs independent agents in parallel, retries failures, and
triggers one report.

<!-- Speaker notes: Analogy: a research desk, not a single analyst. -->

---

# System at a glance

Four layers, each one only talking to its neighbour.

1. **Presentation** — React dashboard, charts, report view
2. **API** — FastAPI, auth, task state, orchestration entry point
3. **Intelligence** — LangGraph supervisor plus four analysis agents
4. **Data** — provider adapters, validation, PostgreSQL

Cross-cutting: authentication, error handling, logging, evaluation.

<!-- Speaker notes: Say the arrow direction out loud: requests down, evidence up. -->

---

# Users and capabilities

Who the system serves, and what they can do.

- Register, sign in, keep a personal research workspace
- Search by ticker or company name across two markets
- Run a research task and watch it progress
- Read the consolidated report with sources and timestamps
- Save stocks, keep a watchlist, revisit past reports

<!-- Speaker notes: Note the workspace boundary: every task belongs to one user. -->

---

# Frontend architecture

React, TypeScript, Tailwind, Plotly.

- Auth pages and protected routes
- Debounced instrument search with keyboard navigation
- Candlestick and line charts with indicator overlays
- Per-agent result cards with citations
- Report view, export button, research history

State is server-driven; the client holds no analytics logic. Numbers come from the
API, never recomputed in the browser.

<!-- Speaker notes: "Client holds no analytics" is a design claim worth defending. -->

---

# Backend architecture

FastAPI, SQLAlchemy 2.x, Alembic, Pydantic.

- Layered: routers, services, providers, validation
- Six routers: health, auth, instruments, research, reports, watchlist
- Provider protocols so market data can be swapped without touching logic
- Uniform error envelope with a request id on every response
- Structured logging that never records credentials or tokens

<!-- Speaker notes: One sentence on why protocols: free data sources break. -->

---

# API surface

Small, predictable, and boring on purpose.

- `POST /api/auth/register | login | refresh | logout`
- `GET  /api/auth/me`, `PATCH /api/auth/me`
- `GET  /api/instruments/search?q=`
- `GET  /api/instruments/{id}/prices?period=2Y`
- Planned: `POST /api/research`, `GET /api/research/{id}`, `GET /api/reports/{id}`
- Planned: watchlist and history endpoints

Errors are machine-readable: `code`, `message`, `details`, `request_id`.

<!-- Speaker notes: Be explicit that the first four bullets are live today, the rest are M3-M4. -->

---

# The multi-agent core

LangGraph state machine, not a chain of prompts.

- **Supervisor** plans the run and dispatches work
- Fundamental, technical and news execute **in parallel**
- **Risk** runs after them, because it needs their conclusions
- **Report agent** runs last, and only if required sections exist
- Every node returns a typed schema; the graph routes on that schema

Checkpointed state means a failed run resumes instead of restarting.

<!-- Speaker notes: The parallel fan-out is what makes the run finish in seconds. -->

---

# What each agent returns

One contract, enforced for all four agents.

- `status` — ok, partial, or unavailable
- `stance` — bullish, bearish, neutral, unavailable
- `metrics` — authoritative numbers from tested code
- `claims` — text plus the source ids that support it
- `limitations` — what could not be measured, and why

No free-form prose can enter the report without passing this envelope.

<!-- Speaker notes: This schema is the reason the evaluation metrics are measurable. -->

---

# The honesty rule

The most important design decision in the project.

- All financial maths runs in tested Python functions, not in the language model
- The model narrates numbers it was given; it never invents them
- A grounding check rejects any figure in prose absent from `metrics`
- If news cannot be fetched, the agent says **unavailable**
- The Risk agent turns that gap into a stated limitation, not a guess

A system that admits gaps scores better than one that fills them.

<!-- Speaker notes: Give the example: no news is reported as no news, never invented. -->

---

# Conflict detection

Where the value is hidden: agents will disagree.

- Each agent emits a directional stance with its supporting signals
- The Risk agent compares stances and flags contradictions
- Example: technical trend up, fundamentals show falling margins
- The report presents both readings and the evidence behind each
- Deterministic comparison, model-written explanation

<!-- Speaker notes: This is the difference between an aggregator and an analyst. -->

---

# Report generation

One document, three visibly distinct kinds of statement.

- Factual data — attributed to a stored source
- Calculated metrics — attributed to a function and its inputs
- Interpretation — labelled as the model's reading, not a fact

Sections: company overview, fundamentals, technicals, news, risk, conflicts,
limitations, sources. Exportable as Markdown and PDF.

<!-- Speaker notes: Show a report page if you have one; the labels are the wow moment. -->

---

# Data layer

Ten tables, one canonical instrument registry.

- `users`, `refresh_tokens`
- `instruments`, `price_bars`, `data_quality_reports`
- `research_tasks`, `agent_results`
- `source_documents`, `research_reports`, `saved_stocks`

`instruments` stores one row per listing, so `RELIANCE.NS` and `TCS.BO` never leak
exchange suffixes into business logic.

<!-- Speaker notes: Emphasise the registry: it is what makes two markets one system. -->

---

# Two markets, one pipeline

US and India differ in currency, timezone, fiscal year and data quality.

- US: NYSE, NASDAQ — USD, New York, calendar year
- India: NSE, BSE — INR, Mumbai, April-March fiscal year

Prices are stored per exchange-local trading date. Currency and timezone come from
the registry and are verified against the provider before anything is stored.

A mismatch aborts the ingest instead of storing contradictory data.

<!-- Speaker notes: Mention the INR crore vs USD thousands trap for later milestones. -->

---

# Data validation pipeline

Nine rules run on every ingest, and every run is persisted.

- Duplicate dates removed, latest kept
- Missing OHLC dropped; above 1% of the window, status degrades
- Impossible prices quarantined: high below low, close outside range, non-positive
- Negative volume clamped and flagged
- Gaps beyond five weekdays flagged
- Stale series flagged when the last bar is over two weekdays old
- 52-week high and low cross-checked against a second provider field

Status is **ok**, **degraded** or **failed** — and the user sees which.

<!-- Speaker notes: This is the slide that answers "how do you know your data is right". -->

---

# Provider strategy on a zero budget

Free tiers only, so reliability is designed, not assumed.

- Prices: Yahoo Finance via yfinance, both markets
- Fundamentals: SEC EDGAR XBRL for US; yfinance statements for India
- News: Google News RSS and company investor-relations feeds
- Fallback: recorded fixtures committed to the repository

`live` proves the integration; `recorded` makes tests and demos deterministic.

<!-- Speaker notes: Say the trade-off plainly: unofficial data, documented, never hidden. -->

---

# Security

Auth is the ownership boundary for the whole application.

- Argon2id password hashing
- 15-minute access JWT, 7-day refresh token, rotated on every use
- Refresh tokens stored only as SHA-256 hashes, revocable server-side
- Reuse of a rotated token revokes the entire session family
- Login rate limiting with lockout
- Another user's task returns 404, not 403, so ids are not enumerable

<!-- Speaker notes: Cookie auth also allows SSE progress without header hacks. -->

---

# Evaluation

The rubric is about trustworthiness, so each criterion has a mechanism.

- **Calculation accuracy** — reference values in unit tests
- **Citation coverage** — share of factual claims with a source id
- **Citation correctness** — sampled audit of claim against source
- **Completion rate** — tasks finishing without manual retry
- **Latency** — p50 and p95 per report
- **Cost** — tokens and provider calls per report

Every metric is a query, not an opinion.

<!-- Speaker notes: Mention that free tier means cost is tokens, not currency. -->

---

# Delivery plan

Eight weeks, four milestones, each with a demo.

- **Weeks 1-2** — schema, backend, auth, registry, validated prices
- **Weeks 3-4** — analytics library and four agents
- **Weeks 5-6** — supervisor, conflict handling, report generation
- **Weeks 7-8** — dashboard, history, evaluation, deployment

<!-- Speaker notes: Agree the cut line now: dual-market depth is the first thing to trim. -->

---

# Where the project stands

Milestone 1 is built, tested and running.

- 10 tables migrated; 50 instruments across two markets
- Auth complete: register, login, refresh rotation, logout, profile, password change
- Search, validated ingestion, persisted quality reports
- React dashboard: chart, quality panel, session handling
- 90 offline tests, lint clean, production build passing

Next: the deterministic analytics library, then the four agents.

<!-- Speaker notes: Be ready for "so where is the AI" — answer: deliberately last. -->

---

# Risks and limitations

Stated up front, because they are part of the design.

- Unofficial market data: delayed, rate limited, no SLA
- No exchange holiday calendar yet, so holidays can look like gaps
- Indian fundamentals are sparse; missing fields are reported, not filled
- Free language-model tiers are rate limited and non-deterministic in wording
- Narrative varies between runs; metrics do not
- PostgreSQL path is configured but only SQLite was verified locally

<!-- Speaker notes: Owning the limitations is stronger than being caught by them. -->

---

# Closing

A research desk that shows its work.

- Four specialists, one supervisor, one cited report
- Numbers computed in tested code; language only interprets
- Every claim traceable to a source, every gap declared
- Two markets, one pipeline, no paid data required

**Ask:** proceed to the analytics and agent layer.

<!-- Speaker notes: End on the ask, not on a thank-you slide. -->
