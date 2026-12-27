# StockSage — AI-Powered Multi-Agent Stock Research Platform

StockSage is a full-stack equity research and advisory platform for **NSE-listed Indian stocks**. Users search any company or ticker symbol, inspect live charts and verified quantitative metrics, read independent analyses from four specialized AI agents coordinated by a LangGraph Supervisor, save stocks to a watchlist, revisit past research runs, and export a complete multi-page PDF report.

> **Disclaimer:** StockSage is an informational research platform, not a registered broker or investment advisor.

- **Live Web App:** https://stocksage-frontend-0wht.onrender.com/
- **API Documentation:** https://stocksage-backend-ssad.onrender.com/docs
- **Evaluation Report:** [EVALUATION.md](EVALUATION.md)

---

## Architecture

```mermaid
flowchart LR
    U[User Browser] --> FE[React + MUI + Plotly]
    FE -->|REST + JWT| BE[FastAPI Backend]
    BE --> MD[Market Data & Quant Engine]
    MD --> YF[yfinance / Screener.in / Google News RSS]
    BE --> LG[LangGraph Supervisor]
    LG --> A1[Fundamental Agent]
    LG --> A2[Technical Agent]
    LG --> A3[News & Sentiment Agent]
    LG --> A4[Risk Agent]
    A1 & A2 & A3 & A4 --> V[Validate + Bounded Retry]
    V --> R[Report Generation Agent]
    BE <--> DB[(Supabase PostgreSQL + Auth + RLS)]
```

---

## Key Features

- **Ticker Search & Progressive Loading:** Autocomplete search over NSE tickers backed by `ticker_map` (`yfinance` OHLCV validation + Screener.in fallback when cloud IPs hit Yahoo rate limits). Reuses search preview data so charts load immediately while agents run in the background.
- **Deterministic Quantitative Engine (`pandas` / `NumPy`):**
  - *Technical:* `SMA-20`, `SMA-50`, `EMA-20`, `RSI-14`, `MACD (12, 26, 9)`, and annualized volatility.
  - *Fundamental:* `P/E`, `P/B`, `ROE`, operating & net margins, `Debt/Equity`, `Current Ratio`, YoY growth, and multi-year financial statements.
  - *Risk:* Peak-to-trough `Max Drawdown`, `95% Daily VaR`, and Sharpe ratio proxy.
- **Multi-Agent Research & LangGraph Orchestration:** Parallel Fundamental, Technical, News & Sentiment, and Risk agents coordinated by a `StateGraph` supervisor with output validation, bounded retries (`MAX_AGENT_RETRIES = 1`), cross-agent conflict detection, and a consolidated Report Generation Agent separating verified metrics from AI interpretation.
- **Workspace & Export:**
  - Interactive Plotly candlestick/line charts (`1mo`, `3mo`, `6mo`, `1y` windows) with indicator overlays.
  - Domain-scoped follow-up Q&A chat for each agent tab.
  - Authenticated **Watchlist** (`saved_stocks`) with quick-switch header chips and **Research History** stored per user under Row-Level Security.
  - One-click **Full PDF Report** export (`jsPDF` + `jspdf-autotable` + `Plotly.toImage`) combining the KPI snapshot, embedded chart, quantitative tables, clickable news links, and all five reports.
- **Admin Dashboard (`/admin`):** Password-protected console backed by a bcrypt hash and session-gated PostgreSQL RPCs (`admin_settings`, `admin_sessions`), showing user counts, a searchable user list, per-user research/watchlist activity, top researched tickers, stance breakdown, latency, and estimated token cost.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Frontend** | React 18, Vite, Material UI, Plotly, `react-markdown`, `jsPDF` + `jspdf-autotable` |
| **Backend** | Python 3.12, FastAPI, Pydantic, LangGraph, `pandas`, `NumPy`, `httpx`, `yfinance` |
| **AI / LLM** | Google Gemini API (structured JSON outputs, retry/backoff, secondary model fallback) |
| **Database & Auth** | Supabase (PostgreSQL, Row-Level Security, ES256 JWKS / HS256 JWT Auth, `pgcrypto`) |
| **Testing & CI/CD** | `pytest`, FastAPI `TestClient`, GitHub Actions CI, Render deployment |

---

## Project Structure

```text
.
├── .github/workflows/ci.yml        # Automated backend pytest & frontend build checks
├── EVALUATION.md                   # Measured evaluation benchmarks, limitations & future scope
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── .env.example
│   ├── app/
│   │   ├── main.py                 # FastAPI entry point, CORS, routers
│   │   ├── core/config.py          # Environment settings
│   │   ├── db/                     # Supabase client, seed tickers, PostgREST persistence
│   │   ├── models/schemas.py       # Pydantic response schemas
│   │   ├── routers/                # auth, search, analysis, agents, history, watchlist, admin
│   │   ├── services/               # Quant math, news aggregation, cache, telemetry
│   │   └── agents/                 # LangGraph supervisor, 4 specialist agents, report agent
│   ├── scripts/evaluate_system.py  # Reproducible evaluation benchmark runner
│   └── tests/                      # Unit & integration test suites
├── frontend/
│   ├── package.json
│   ├── .env.example
│   └── src/
│       ├── App.jsx                 # Routes & theme
│       ├── lib/                    # API base URL, Supabase auth helper, PDF exporter
│       ├── components/             # StockChart, AgentChatSidebar, SearchResultModal
│       └── pages/                  # Landing, Search, Login, Dashboard, Admin
└── supabase/migrations/            # Ordered PostgreSQL schema, seeds, RLS & admin RPCs
```

---

## Core API Endpoints

| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Health check |
| `GET` | `/api/search/public?q=...` | Public | NSE ticker & company autocomplete |
| `GET` | `/api/analysis/technical` | Public | OHLCV chart data & technical indicators |
| `GET` | `/api/analysis/snapshot` | Public | Full deterministic snapshot (chart, ratios, risk, news) |
| `GET` | `/api/agents/analyze` | Optional JWT | Runs LangGraph workflow; persists when signed in |
| `POST` | `/api/agents/chat` | Public | Domain-scoped follow-up Q&A |
| `GET` | `/api/history` | Bearer JWT | Lists signed-in user's saved research runs |
| `GET` | `/api/history/{task_id}/export` | Bearer JWT | Exports saved report as Markdown |
| `GET/POST/DELETE` | `/api/watchlist` | Bearer JWT | Manage user's saved stocks |
| `POST` | `/api/admin/login` | Password | Creates DB-backed admin session token |
| `GET` | `/api/admin/overview` | Admin Token | User list, aggregate stats & session telemetry |
| `GET` | `/api/admin/users/{user_id}` | Admin Token | Per-user watchlist & research activity |

---

## Database Schema (Supabase PostgreSQL)

Applied via ordered migrations in `supabase/migrations/`:

- `profiles` — User profile extension (`display_name`, `preferred_market`)
- `ticker_map` — Searchable NSE ticker mapping (public read)
- `research_tasks` — Per-user stock queries, timeframe, status, and timestamps
- `agent_results` — Individual agent & supervisor outputs, status, errors, and execution times
- `source_documents` — Grounding market/news URLs, publication dates, and content hashes
- `research_reports` — Consolidated Markdown reports, stance, confidence, and limitations
- `saved_stocks` — User watchlists (`UNIQUE (user_id, ticker_symbol)`)
- `admin_settings` & `admin_sessions` — Hashed admin password and active sessions gated by `SECURITY DEFINER` RPCs

---

## Environment Variables

**Backend (`backend/.env`):**

| Variable | Description |
| :--- | :--- |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_KEY` | Supabase API key (publishable or service role) |
| `SUPABASE_JWT_SECRET` | Optional legacy HS256 JWT secret (ES256 uses JWKS automatically) |
| `FRONTEND_URL` | Allowed CORS frontend origin |
| `ENVIRONMENT` | `development` or `production` |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Primary Gemini model (default: `gemini-3.5-flash-lite`) |

**Frontend (`frontend/.env`):**

| Variable | Description |
| :--- | :--- |
| `VITE_API_URL` | Backend API base URL |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon / publishable key |

---

## Local Setup & Verification

```bash
# Backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload

# Frontend
cd frontend
npm install
cp .env.example .env
npm run dev

# Tests & evaluation
cd backend && pytest -v tests/
cd backend && python scripts/evaluate_system.py
cd frontend && npm run build
```

---

## Key Evaluation Results

See [EVALUATION.md](EVALUATION.md) for the full report, limitations, and future enhancements:

- **Calculation Accuracy:** `100.0%` (`8 / 8` reference formula checks passed)
- **Citation Coverage:** `6–10` verified source URLs per analyzed stock
- **Report Completeness:** `100.0%` (`5 / 5` required sections verified)
- **Automated Tests:** `39` passing `pytest` tests + passing Vite production build
