# Milestone 1 mentor presentation - speaker notes

## Assessment
Compared the repository with the PDF's Milestone 1 tasks and evaluation criteria. The existing Milestone 1 tests now pass (8 passed). No live provider calls were made.

All five Milestone 1 evaluation criteria are implemented. Data validation checks dates, duplicates, available OHLCV values, price consistency, and nonnegative volume. Missing provider fields are reported, and the API marks those results as partial. The chart still displays daily closing prices only. The PDF schedules financial analysis and individual agents for Milestone 2, LangGraph orchestration for Milestone 3, and full dashboard integration and deployment for Milestone 4.

## Speaking notes

### 1. Milestone 1
?Milestone 1 established the requirements and technical foundation: scope, data providers, schema, backend, frontend, and a working stock-history path. I will show the live research flow and its data-quality summary.?

### 2. Checklist
?The backend is set up in FastAPI. The six entities in the brief are modeled in SQLAlchemy and SQLite. Users can search tickers and retrieve daily history through the dashboard. The React UI calls protected endpoints with a bearer token. The backend now checks dates, duplicate observations, finite numeric OHLCV values, positive prices, nonnegative volume, and consistent OHLC ranges. It returns valid and rejected row counts, duplicate-date counts, and missing provider fields.?

### 3. Implementation
?The dashboard fetches daily closing prices through yfinance and supports multiple date windows. If BSE history is too short, it tries the matching NSE symbol and discloses which listing supplied the data. News is a separate NewsData.io request that returns linked headlines with attribution and publication dates.?

### 4. Architecture
?The browser calls FastAPI. Authentication uses hashed passwords and JWTs. The stock route validates the request and returned market observations before providing chart points and a data-quality summary. The news route calls NewsData.io. SQLite is the local database. LangGraph and agent execution are later milestones, not part of this milestone.?

### 5. Schema
?The schema includes users, research tasks, agent results, source documents, research reports, and saved stocks. Relationships, cascade behavior, and uniqueness constraints are modeled. The app creates tables at startup; CRUD flows for saved stocks, research history, sources, and reports, plus migrations, remain future work.?

### 6. Demo
?Sign in, research RELIANCE.BO, and show the snapshot and chart. Point out the selected date range and the actual data symbol. Below the chart, show the number of valid and rejected rows and any duplicate dates or missing fields. Then show recent news links and change the chart range. If the news provider is unavailable, its error state is independent of the price chart.?

### 7. Next milestone
?The validation checks now cover the issues identified in the review. The chart remains close-only, while the backend validates all OHLCV fields Yahoo supplies. Milestone 2 adds financial ratios, technical indicators, individual analysis agents, and independent calculation validation. Milestone 3 adds LangGraph supervision and report generation.?

### 8. Close
?The full-stack and data foundation is operational, all six requested tables are modeled, and all five Milestone 1 evaluation criteria are implemented. Data exclusions and missing provider fields are visible in the research result. The next milestone moves into validated analysis tools and individual agents.?

## Demo checklist

- Start the backend from `backend` using the project virtual environment and start Vite from `frontend`.
- Ensure the local `backend/.env` is configured; do not show credentials on screen.
- Have a demo account ready or register before the meeting.
- Use `RELIANCE.BO` or another known selector entry and demonstrate one date-range change.
- If an external provider is unavailable, explain that provider coverage and quotas are outside the local application.
- Treat prices as educational historical data, not investment advice.

## Evidence

- `backend/app/main.py`: FastAPI app, routers, health endpoint, startup schema creation.
- `backend/app/routes/auth.py` and `backend/app/core/security.py`: registration, login, password hashing, JWTs.
- `backend/app/routes/stock.py`: ticker/date handling, provider fetch, OHLCV validation, duplicate detection, BSE-to-NSE fallback, and cache.
- `backend/app/routes/news.py`: NewsData.io filtering, attribution, links, caching, and provider errors.
- `backend/app/db/models.py`: six tables, relationships, constraints, and cascades.
- `frontend/src/App.jsx` and `frontend/src/components/PriceChart.jsx`: dashboard, chart, source label, validation summary, and news.
- `docs/milestone-1-design.md`: project scope, providers, and milestone boundaries.
- `backend/tests/test_milestone1.py`: schema, auth, date-range, fallback, news, duplicate-date, OHLCV, and missing-field tests; 8 passed.

## PDF evaluation matrix

| Criterion | Status | Evidence |
|---|---|---|
| Backend scaffolding | Complete | FastAPI app, API routes, JWT dependencies, health endpoint |
| Database schema | Implemented | Six requested tables and relationships; CRUD and migrations remain later work |
| Stock search and historical data | Implemented | Ticker endpoint, date ranges, dashboard, BSE/NSE fallback |
| Data validation | Implemented | Duplicate dates, missing/nonnumeric values, finite OHLCV, OHLC consistency, positive prices, nonnegative volume; exclusions are reported |
| Frontend communication | Implemented | React authenticated requests to FastAPI |

## Credential handling

`backend/.env.example` now uses a placeholder. Do not show or commit credentials. If the local API token is active, rotate it in the provider console and keep credentials only in the ignored local `.env` file.
