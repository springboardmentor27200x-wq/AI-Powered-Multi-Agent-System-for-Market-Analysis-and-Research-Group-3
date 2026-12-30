# MarketPulse: Analyze. Research. Invest.

A multi-agent stock research platform.

Milestone 1: requirements, database design, backend setup, authentication, stock search and historical data retrieval.
Milestone 2 (added): financial calculations, four research agents (technical, fundamental, news, risk), a research dashboard. See [MILESTONE2.md](MILESTONE2.md).
Milestone 3 (added): a LangGraph supervisor that plans, runs, validates and retries the agents, finds conflicts and writes a consolidated report. Data stays in MongoDB. See [MILESTONE3.md](MILESTONE3.md).
Milestone 4 (added): a watchlist, a calculation-accuracy and citation-quality evaluation page, request logging, and a Docker/nginx/Caddy deployment setup. See [MILESTONE4.md](MILESTONE4.md).
Milestone 5 (added): finding explanations, a report-aware assistant, company comparison and price alerts.

Stack: React + Tailwind + Plotly, FastAPI, MongoDB, JWT.

## Scope decisions
- **Markets:** NSE, BSE (India) and NYSE/Nasdaq (US). NSE is the default.
- **Initial universe:** any equity/ETF the data provider knows; ~20 large caps are the offline search fallback.
- **Analysis periods:** 1mo, 3mo, 6mo, 1y (default), 2y, 5y, max. Intervals: daily, weekly, monthly.
- **Data provider:** Yahoo Finance via `yfinance` (free, no key, unofficial, may rate-limit). It sits behind a `MarketDataProvider` interface so another API can replace it.
- **Database:** MongoDB (local or Atlas), accessed with PyMongo.
- **Auth:** email + password (scrypt hashes), JWT bearer tokens (HS256).

## Run it

**1. MongoDB** (pick one)
```bash
docker compose up mongo        # local MongoDB on :27017
```
or create a free MongoDB Atlas cluster and copy its connection string into `MONGODB_URI`.

**2. Backend** (Python 3.11+)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env     # then set JWT_SECRET (and MONGODB_URI if using Atlas; NEWS_API_KEY for news)
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs. Collections and indexes are created on startup.

**3. Frontend** (Node 20.19+ or 22.12+)
```bash
cd frontend && npm install && npm run dev
```
Open http://localhost:5173, create an account, search a company and press **Run research**. The assistant and
comparison pages use your saved reports. Alerts are on the Watchlist page and are checked only when you press
**Check now**. The UI loads IBM Plex Sans from Google Fonts (falls back to system fonts offline).

**Tests:** `cd backend && pytest -v` (uses `mongomock`, so no running MongoDB needed).

## API
All routes except `/api/health` and `/api/auth/register|login` need `Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness + database ping |
| POST | `/api/auth/register` | Create account, returns token |
| POST | `/api/auth/login` | Returns token |
| GET | `/api/auth/me` | Current user + preferences |
| PUT | `/api/auth/preferences` | Default market and analysis period |
| GET | `/api/stocks/search?q=&market=` | Search by company name or ticker |
| GET | `/api/stocks/{ticker}/history?market=&period=&interval=` | Validated OHLCV + validation report + source metadata |
| GET | `/api/stocks/{ticker}/profile?market=` | Company profile |
| POST | `/api/tasks` | Create research task, store source record (`data_collected`) |
| GET | `/api/tasks`, `/api/tasks/{id}` | Your research history (own tasks only) |
| GET / POST / DELETE | `/api/saved`, `/api/saved/{ticker}` | Watchlist |
| POST | `/api/tasks/{id}/agents/run-all?peers=TCS,INFY` | **M2.** Run technical, fundamental, news and risk agents; results are stored |
| POST | `/api/tasks/{id}/agents/{technical\|fundamental\|news\|risk}` | **M2.** Run one agent (risk reuses the stored results of the others) |
| GET | `/api/tasks/{id}/agents` | **M2.** Stored agent results for a task |
| POST | `/api/tasks/{id}/research` | **M3.** Start the supervised workflow (plan, run, validate, retry, report) |
| GET | `/api/tasks/{id}/progress` | **M3.** Live workflow progress and supervisor log |
| GET | `/api/tasks/{id}/report` | **M3.** Consolidated report (`?format=markdown` to download) |
| GET / POST / DELETE | `/api/saved`, `/api/saved/{ticker}` | **M4 UI.** Watchlist (endpoints existed since Milestone 1) |
| GET | `/api/evaluation/calculations` | **M4.** Calculation-accuracy self-test |
| GET | `/api/evaluation/summary` | **M4.** Agent completion, error recovery, response time, cost, report quality |

| GET / POST | `/api/assistant/reports`, `/history`, `/ask` | **M5.** Questions about your saved reports |
| POST | `/api/comparison` | **M5.** Compare 2 to 4 of your reports |
| GET / POST / PUT / DELETE | `/api/alerts`, `/check`, `/events`, `/{id}` | **M5.** Price alerts and history |

## MongoDB collections
`users`, `research_tasks`, `agent_results`, `source_documents`, `research_reports`, `saved_stocks`,
`assistant_conversations`, `alert_rules`, `alert_events`.
Unique indexes: `users.email`, `saved_stocks(user_id, ticker)`, `research_reports.task_id`. Shapes are documented in `backend/app/models.py`.

## Milestone 1 checklist
| Requirement | Where |
|---|---|
| Backend scaffolding | `backend/app/` |
| Database schema | `backend/app/models.py` (MongoDB collections + indexes) |
| Registration, login, JWT, secure hashing | `routers/auth.py`, `security.py`, `deps.py` |
| User-specific history, watchlist, preferences | `routers/stocks.py` (tasks), `routers/saved.py`, `PUT /api/auth/preferences` |
| Stock search, OHLCV retrieval | `routers/stocks.py`, `services/market_data.py` |
| Sources + retrieval timestamps | `SourceInfo`; `source_documents` collection |
| Validation (missing, duplicates, inconsistent) | `services/validation.py` |
| Frontend ↔ backend | `frontend/src/` (login page, workspace, charts) |

## Before deploying
Set a long random `JWT_SECRET`, serve over HTTPS, restrict `CORS_ORIGINS`, and add rate limiting on `/api/auth/login`. The token is kept in `localStorage` for simplicity; move to an httpOnly cookie if XSS risk matters for your deployment.

## Folder structure
```text
stock-research-analyst/
├── backend/
│   ├── app/
│   │   ├── agents/        technical, fundamental, news, risk
│   │   ├── analysis/      indicators, ratios, conflicts, explanations (M5)
│   │   ├── evaluation/    calculation, citation and system metrics
│   │   ├── routers/       auth, stocks, analysis, research, saved, evaluation,
│   │   │                  assistant, comparison, alerts (last three M5)
│   │   ├── services/      market data, news, sentiment, analysis, store, validation,
│   │   │                  assistant, comparison, alerts (last three M5)
│   │   ├── supervisor/    LangGraph workflow, planner, guard, report
│   │   └── main.py, config.py, database.py, deps.py, llm.py, models.py, schemas.py, security.py
│   ├── scripts/
│   ├── tests/
│   ├── Dockerfile, pytest.ini
│   └── requirements.txt, .env.example
├── frontend/
│   ├── src/
│   │   ├── components/    layout, sign-in, charts, AlertPanel, FindingExplanation
│   │   ├── pages/         one per route, incl. AssistantPage and ComparePage
│   │   ├── state/         ResearchContext.jsx
│   │   ├── lib/           router.js, indicators.js
│   │   └── App.jsx, main.jsx, api.js, format.js, index.css
│   └── public/, index.html, package.json, vite.config.js, Dockerfile, nginx.conf
├── deploy/                deployment files
├── docker-compose.yml
└── README.md, MILESTONE2.md, MILESTONE3.md, MILESTONE4.md
```
