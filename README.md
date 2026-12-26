# EquityLens — AI-Powered Multi-Agent Stock Research Analyst

**EquityLens** (*Multi-Agent Stock Research Analyst*) is an academic and enterprise-oriented financial research web platform developed for the **Infosys Springboard internship**, focused on Indian equities listed on the **National Stock Exchange (NSE)** and **Bombay Stock Exchange (BSE)**.

**Current Release Candidate:** `equitylens-v1.0.0-rc1` *(Release candidate identifier only; not a live production deployment or Git tag)*

---

## 1. Problem Statement & Project Overview

Retail learners and early-stage equity analysts frequently rely on fragmented price charts, standalone ratios, or unverified market commentary without understanding data freshness, accounting basis constraints, downside risk, or AI hallucination limits. EquityLens addresses this through:

1. **Automated Multi-Source Ingestion & Validation:** Collects market OHLCV prices, corporate financial statements, Investor Relations (IR) filings, and financial news into PostgreSQL with strict OHLCV validation and deduplication.
2. **Coordinated Multi-Agent Analysis:** Combines deterministic Python financial/quantitative engines with four specialized agents (**Fundamental**, **Technical**, **News & Sentiment**, **Risk**) orchestrated by a **LangGraph Supervisor** over a single consistent `REPEATABLE READ` PostgreSQL snapshot.
3. **Evidence Grounding & Transparency:** Isolates deterministic numeric calculations from Google Gemini narrative synthesis, enforces Pydantic schemas, discloses coverage gaps explicitly, and persists immutable reports with ReportLab PDF export.
4. **Financial Literacy & Safe Exploration:** Pairs progressive metric explanations (`39` topics), a non-advisory client-side **Investment Explorer**, a personal **Watchlist**, visual stock/report comparisons, and a context-aware **Research Copilot**.

---

## 2. System Architecture Overview

```mermaid
flowchart TD
    subgraph UI["React 19 + Vite Frontend"]
        Public["Public Landing, Auth, Forgot/Reset Password, Demo Request"]
        Workspace["Protected Workspace: Overview, Investment Explorer, Stock Explorer, Watchlist, Market Data, 4 Specialist Agents, Comprehensive Research, History, Comparisons"]
        CopilotUI["Context-Aware Research Copilot & Plain-English Literacy Cards"]
        AdminUI["RBAC Admin Console (Ops, Agent & Copilot Analytics, Governance, Evaluation)"]
    end

    subgraph API["FastAPI Backend (/api/v1, --workers 1)"]
        Auth["Argon2id + HttpOnly Sessions + Origin/CSRF + Security Headers"]
        DataSvc["DataService (Per-Stock Locks, Cooldowns, Collectors, HybridScheduler)"]
        Agents["4 Specialist Engines: Fundamental, Technical, News Sentiment, Risk"]
        LangGraph["LangGraph StateGraph Supervisor (Snapshot -> Parallel 3 -> Join -> Risk -> Synthesis -> Persist)"]
        CopilotSvc["Copilot Router (Deterministic Fast Paths + Grounded Gemini)"]
        PDF["ReportLab Consolidated PDF Exporter"]
    end

    subgraph Storage["PostgreSQL (21 Models + alembic_version, Rev 0012)"]
        PG["Stocks, OHLCV, Metrics, Docs, News, Research Tasks, Agent Results, Workflows JSONB, Users, Sessions, Watchlist, Copilot, Usage Logs"]
    end

    subgraph External["External Providers (Configurable Kill Switches)"]
        YF["Yahoo Finance (yfinance OHLCV / Statements)"]
        RSS["Google News RSS & Official IR / Exchange Portals"]
        Gemini["Google Gemini API (Bounded Semaphore(2) & Quotas)"]
    end

    Public & Workspace & CopilotUI & AdminUI -->|"/api/v1 (Same-Origin Proxy / CORS)"| Auth
    Auth --> DataSvc & Agents & LangGraph & CopilotSvc & PDF
    DataSvc <--> PG
    Agents & LangGraph & CopilotSvc & PDF <--> PG
    DataSvc --> YF & RSS
    Agents & LangGraph & CopilotSvc --> Gemini
```

---

## 3. Technology Stack

| Layer | Technologies & Verified Versions |
|---|---|
| **Frontend** | React `19.3.1`, React Router DOM `7.18.6`, Vite `8.3.8`, TradingView Lightweight Charts `5.3.0`, Lucide React `1.79.0`, Oxlint `1.95.0` |
| **Backend** | Python `3.13+`, FastAPI `0.165.0`, Uvicorn `0.54.0`, Pydantic `2.14.4`, Pydantic-Settings `2.16.3`, LangGraph `1.2.25`, Google GenAI SDK `3.6.1`, ReportLab `5.1.3` |
| **Data & Analytics** | Pandas `3.1.1`, NumPy `2.5.5`, yfinance `1.8.0`, Requests `2.34.2`, BeautifulSoup4 `4.15.0`, lxml `6.1.3`, feedparser `6.0.14`, pypdf `7.1.1`, python-dateutil `4.0.0` |
| **Database & Auth** | PostgreSQL (`15+` / verified locally on `19`), SQLAlchemy `2.1.9`, Alembic `1.20.1`, `psycopg2-binary 2.9.13`, `argon2-cffi 25.1.0` |
| **Verification** | Pytest `9.2.0`, httpx `0.28.1`, isolated external Playwright browser suite (`53/53`), independent analytical evaluation runner (`33/33`) |

---

## 4. Core Capabilities Implemented

- **Four Specialist Agents & LangGraph Supervisor:**
  - **Fundamental (`fund-v5-wave-d`):** Statement validation, consolidated/standalone & currency consistency, discrete 4-quarter TTM cash-flow/income aggregation, margins, ROE/ROA, Debt/Equity, Current Ratio, YoY growth, valuation, and deterministic verdicts.
  - **Technical (`tech-v4-wave-c`):** Minimum 20 sessions on corporate-action adjusted prices, SMA 20/50/200, EMA 12/26, MACD `(12, 26, 9)`, Wilder's RSI 14, volatility, support/resistance, and floor pivots.
  - **News & Sentiment (`news-v4-wave-c`):** URL/fingerprint deduplication, 90-day recency filter, social/stub exclusion, time-weighted sentiment composite.
  - **Risk (`risk-v5-wave-d`):** Synchronized post-join execution consuming deterministic peer signals; annualized/20d volatility, period & 52-week Max Drawdown, 95% Parametric & Empirical VaR, divergence flags, and stress scenario context.
  - **LangGraph `StateGraph`:** `START` -> `initialize_workflow` -> `validate_request` -> `prepare_data` -> `capture_shared_snapshot` -> parallel `[fundamental, technical, news_sentiment]` -> `specialist_join` -> `risk_analysis` -> `conflict_detection` -> `supervisor_synthesis` -> `validate_report` -> `persist_report` -> `END`, with deterministic fallback and ReportLab PDF export.
- **Data Collection & Evidence Validation:** `MarketDataValidator` (6 OHLCV integrity gates), SHA-256 news deduplication, IR document scraping with honest `RESTRICTED`/`UNAVAILABLE` disclosure (zero CAPTCHA bypass), per-stock locks, and manual refresh cooldowns.
- **Investment Explorer & Financial Education:** Standalone client-side monthly SIP/lump-sum allocation explorer with suitability-vs-affordability warnings and `39` progressive-disclosure literacy topics across workspace metrics.
- **Context-Aware Research Copilot:** Compact floating assistant capturing page, active security, period, and report context; deterministic fast paths answer glossary/metric/history queries at zero Gemini tokens before falling back to grounded Gemini synthesis.
- **Authentication, Recovery & Admin Governance:** Argon2id hashing, opaque HttpOnly cookie sessions, `Origin`/`Referer` + `X-CSRF-Token`, `/forgot-password` & `/reset-password` (SMTP/Mailpit/disabled modes), authenticated password change, RBAC Admin Dashboard, provider quota limits (`15 RPM`, `500 RPD`, `500k` tokens/day), and DB health diagnostics.

---

## 5. Local Development Setup (Windows / Linux)

### 5.1 Prerequisites
- **Python 3.11+** (`3.13` verified locally)
- **Node.js 18+** & `npm`
- **PostgreSQL 15+** with databases `stock_analyst` (local dev) and `stock_analyst_test` (isolated test runs)

### 5.2 Backend Setup & Migrations
```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate

# 2. Install Python dependencies
pip install -r backend/requirements.txt

# 3. Configure environment variables securely (never commit backend/.env)
Copy-Item backend\.env.example backend\.env
# Edit backend/.env to set DATABASE_URL, GEMINI_API_KEY, CORS_ORIGINS, and EMAIL_DELIVERY_MODE

# 4. Run database migrations (non-destructive)
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head

# 5. Create an initial admin account interactively (if needed)
.\.venv\Scripts\python.exe -m backend.scripts.create_admin --help
```

### 5.3 Running Backend & Frontend Locally
Use **single-worker** mode without `--reload` for stable operation matching the supported architecture (`--workers 1`):
```powershell
# Terminal 1 — Backend API (FastAPI + Uvicorn, single worker)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1

# Terminal 2 — Frontend UI (Vite dev server)
cd frontend
npm install
npm.cmd run dev
```
Open `http://localhost:5173` in a browser (Swagger docs available at `http://127.0.0.1:8000/docs` while `DEBUG=true`).

For local Docker Compose setup (isolated PostgreSQL container, explicit `equitylens_migrator` migration step, and same-origin Nginx reverse proxy on `http://127.0.0.1:8080`), see [Docker Containerization Guide](docs/DOCKER.md). Cloud/Azure deployment, TLS termination, and CI/CD remain pending.

### 5.4 Running Automated Verification Suites
```powershell
# Export explicit restricted test database credentials (never point at operational stock_analyst or superuser)
$env:EQUITYLENS_TEST_DATABASE_URL="postgresql+psycopg2://equitylens_test:<test_password>@127.0.0.1:5432/stock_analyst_test"
$env:EQUITYLENS_TEST_MIGRATION_DATABASE_URL="postgresql+psycopg2://equitylens_test:<test_password>@127.0.0.1:5432/stock_analyst_w3_mig_test"

# Backend pytest suite (122 tests against isolated stock_analyst_test)
.\.venv\Scripts\python.exe -m pytest backend/tests -q

# Independent analytical evaluation suite (33 checks in external temp scratch dir, preserves baseline)
.\.venv\Scripts\python.exe backend/tests/evaluation_runner.py --cleanup

# Frontend lint and production build
cd frontend
npm.cmd run lint
npm.cmd run build
```

---

## 6. Documentation Index

- [Architecture & LangGraph Design](docs/ARCHITECTURE.md)
- [PostgreSQL Database & Migrations](docs/DATABASE.md)
- [Requirements & Milestone Mapping](docs/REQUIREMENTS.md)
- [Evaluation, Tests & KPI Reference](docs/EVALUATION.md)
- [Security & Access Control](docs/SECURITY.md)
- [Deployment & Portability Guide](docs/DEPLOYMENT.md)
- [Docker Containerization Guide](docs/DOCKER.md)
- [Release Notes (`equitylens-v1.0.0-rc1`)](docs/RELEASE_NOTES.md)
- [Governance & Exception Summary](docs/GOVERNANCE_AND_EXCEPTIONS.md)

---

## 7. Known Limitations & Disclaimers

- **Educational & Research Disclaimer:** EquityLens is an academic/internship financial research prototype. Outputs are **not** personalized financial or investment advice, do not guarantee accuracy or returns, and rely on deterministic calculations paired with bounded AI narrative synthesis.
- **Single-Worker Architecture:** Rate limiters, refresh cooldowns, scheduler, snapshot registry, and recovery queue are process-local (`--workers 1`, single replica).
- **Market Data Terms:** `yfinance` and free RSS feeds are used strictly for research/demonstration and are not licensed for commercial market-data redistribution.
- **Pending Production Readiness Items:** Docker containerization, CI/CD pipelines, external SMTP inbox verification, HTTPS proxy TLS termination, interactive operational owner-account browser check, and human participant comprehension evaluation (`5`-task study) remain pending. **Project licensing terms await formal internship IP confirmation.**
