# MarketPulse: Analyze. Research. Invest.

A multi-agent stock research platform for NSE, BSE and NYSE/Nasdaq companies. Four specialised agents study technicals, fundamentals, news and risk, and a LangGraph supervisor combines their findings into one report with sources and limitations.

**Live demo:** https://ai-powered-multi-agent-system-for-market-nz6k.onrender.com
The free backend sleeps when idle, so the first request may take about a minute.

*A research aid, not investment advice.*

## Features
- Stock search, price history and data validation
- Technical, Fundamental, News and Risk agents, coordinated by a supervisor with retries
- Consolidated report with conflicts, sources, limitations and Markdown/PDF export
- "Why this finding?" explanations
- Assistant that answers from a saved report (quotes passages; writes answers if an Anthropic key is set)
- Company comparison, watchlist, on-demand price alerts, research history and evaluation page

## Architecture
```mermaid
flowchart LR
  U[User] --> F[React app]
  F --> A[FastAPI]
  A --> S[LangGraph supervisor]
  S --> T[Technical] & N[Fundamental] & W[News] & R[Risk]
  S --> P[Report]
  A --> D[(MongoDB)]
  A --> X[Yahoo Finance, NewsAPI]
```

## Tech stack
React, Vite, Tailwind CSS, Plotly, FastAPI, LangGraph, pandas, NumPy, MongoDB, JWT, Docker, Render.

**Database note:** the original brief suggests PostgreSQL. This project uses MongoDB (Atlas), which suits the nested agent outputs and reports.

## Scope decisions
- **Markets:** NSE, BSE (India) and NYSE/Nasdaq (US). NSE is the default.
- **Initial universe:** any equity/ETF the data provider knows; ~20 large caps are the offline search fallback.
- **Analysis periods:** 1mo, 3mo, 6mo, 1y (default), 2y, 5y, max. Intervals: daily, weekly, monthly.
- **Data provider:** Yahoo Finance via `yfinance` (free, no key, unofficial, may rate-limit). It sits behind a `MarketDataProvider` interface so another API can replace it.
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

## Testing and evaluation
| Check | Result (December 30, 2026) |
|---|---|
| Backend tests (`cd backend && pytest`, uses `mongomock`) | 188 passed |
| Calculation self-test against independent implementations | 17 of 17 passed |
| Frontend production build | Passes |

Citation coverage, completion rate and response time are shown on the Evaluation page. See [MILESTONE4.md](MILESTONE4.md) for how they are calculated.

## Deployment
| Part | Service | Settings |
|---|---|---|
| Backend | Render Web Service (Docker), root `backend` | `MONGODB_URI`, `MONGODB_DB`, `JWT_SECRET`, `CORS_ORIGINS`, `NEWS_API_KEY`, optional `ANTHROPIC_API_KEY` |
| Frontend | Render Static Site, root `frontend`, publish `dist` | Rewrite `/api/*` to the backend's `/api/*` |
| Database | MongoDB Atlas | Allow Render's addresses under Network Access |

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
| GET | `/api/evaluation/calculations` | **M4.** Calculation-accuracy self-test |
| GET | `/api/evaluation/summary` | **M4.** Agent completion, error recovery, response time, cost, report quality |
| GET / POST | `/api/assistant/reports`, `/history`, `/ask` | **M5.** Questions about your saved reports |
| POST | `/api/comparison` | **M5.** Compare 2 to 4 of your reports |
| GET / POST / PUT / DELETE | `/api/alerts`, `/check`, `/events`, `/{id}` | **M5.** Price alerts and history |

## MongoDB collections
`users`, `research_tasks`, `agent_results`, `source_documents`, `research_reports`, `saved_stocks`,
`assistant_conversations`, `alert_rules`, `alert_events`.
Unique indexes: `users.email`, `saved_stocks(user_id, ticker)`, `research_reports.task_id`. Shapes are documented in `backend/app/models.py`.

## Milestones
[Milestone 2](MILESTONE2.md) (agents), [Milestone 3](MILESTONE3.md) (supervisor and report), [Milestone 4](MILESTONE4.md) (watchlist, evaluation, deployment files). Milestone 5 added explanations, the assistant, comparison and alerts.

## Limitations
- Yahoo Finance is unofficial, may be delayed and may rate-limit requests.
- News sentiment is word-list based and reads headlines and descriptions only.
- Alerts are checked only when requested; there are no notifications.
- Citation checks confirm links and numbers, not whether a source supports a claim.
- No login rate limiting, and the token is kept in `localStorage`.
- No automated frontend tests or CI pipeline.

## Future enhancements
- Scheduled alert checks with email notifications
- A licensed market data provider
- Login rate limiting and httpOnly cookies
- GitHub Actions and browser tests

## Folder structure
```text
.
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
