# stockResearch — market research workspace

The app provides a React research dashboard and a FastAPI backend. User accounts
are stored in the existing root-level `stock_research.db` SQLite database;
passwords are stored as salted PBKDF2 hashes, never as plain text. Successful
registration and login create a seven-day, HTTP-only HS256 JWT cookie with
server-side revocation. Set `JWT_SECRET_KEY` to a persistent random secret of
at least 32 bytes. Research endpoints require a valid session.

## Financial research

After signing in, search for a company name or ticker to view one year of adjusted daily prices
and structured research outputs:

- **Fundamental:** provider-reported valuation, leverage, liquidity, profitability,
  growth, and cash-flow ratios. Available annual revenue, operating income, and
  net income history is compared; revenue and earnings growth are derived from
  annual statements when provider ratios are missing. Structured output includes
  evidence-based strengths, areas to review, and a conclusion. Unavailable or
  inconsistent ratios are flagged rather than filled with estimates.
- **Technical:** 20/50-day SMA, 12/26-day EMA, 14-day RSI, and MACD with signal
  and histogram series, plus 20-day historical volatility. Daily adjusted-close
  history, RSI, and MACD are charted across the available one-year trading
  history; SMA and EMA overlays can be toggled in the price chart. The price
  chart also offers candlesticks when the provider supplies valid OHLC data.
  Trend labels are Bullish, Bearish, or Neutral; short histories are marked
  insufficient rather than assigned a signal.
- **News and sentiment:** linked Yahoo Finance headlines (with a Google News
  RSS fallback), publisher, precise publication date and time, and available
  provider summaries for up to five recent stories. Each story includes its
  keyword-based sentiment and event tag with a link to the original source.
  Duplicates are removed,
  likely earnings/acquisition/regulatory headlines are tagged, and mixed
  sentiment is reported as uncertain. Publishers may not provide summaries;
  sentiment is a simple keyword signal, not a full-text editorial assessment.
- **Risk:** annualized historical volatility, maximum drawdown, historical daily
  95% VaR, Sharpe ratio, and beta versus SPY. Missing benchmark and sector risk
  data are explicitly identified. Volatility classification uses Low below 20%,
  Moderate from 20% to below 35%, and High at 35% or above; missing volatility
  remains Insufficient data.
- **Anomaly screening:** robust outlier checks on available daily price returns,
  trading volume, and rolling volatility. Nearby dated headlines are temporal
  context only, not proof of cause. Volume detection is partial when history is
  missing or incomplete.
- **Relationship context:** provider-reported sector and industry
  classifications are shown as sourced classification links. Competitor,
  supplier, and customer claims are omitted unless reliably sourced.
- **Evidence records:** facts, calculations, and interpretations carry source
  links where available, publication/retrieval timestamps, freshness,
  supporting/contradictory notes, and heuristic confidence. A source link is
  not an independent audit of the claim.
- **Scenario simulation:** authenticated users can vary revenue, operating
  costs, interest rates, debt, and market drawdown. Results are saved
  hypothetical arithmetic against available reported financials, with
  assumptions and missing-data limitations. They are not predictions.
- **Signal accountability:** immutable snapshots preserve the original
  technical direction and baseline close. After 20 trading sessions, subsequent
  available closes can be evaluated for directional agreement and grouped by
  stored SPY market condition and risk level. These are historical signal
  metrics, not price forecasts; incomplete horizons remain pending.
- **Timeline and preferences:** saved reports include daily close, financial
  period, sourced news, anomaly, and risk events. Per-user horizon, risk
  tolerance, preferred sectors, and saved symbols are persisted; saved symbols
  remain quick-access priorities. Preferences do not execute trades or promise
  outcomes.

The market data adapter uses Yahoo Finance through `yfinance`; no API key is
required. If company fundamentals, news, or the SPY benchmark are missing, the
relevant agent returns a partial or unavailable status with warnings; price
history failures are returned as API errors rather than placeholder market data.
Duplicate trading dates are removed, invalid closing prices are excluded, and
missing or inconsistent OHLC/volume values are reported and omitted where
appropriate.
These historical indicators are informational and are not investment advice.

All research routes require the existing authenticated session. The company
search box shows Yahoo Finance matches as the user types; choose the intended
listed company before analysis. The popular tickers shown are shortcuts, not a
search restriction. Coverage depends on symbols available from Yahoo Finance.
The dashboard runs the complete research workflow through `POST /api/research`.
A LangGraph supervisor fetches market data once, runs the four original typed
agents plus anomaly, relationship, and signal-accountability agents with bounded
retries, validates their outputs, verifies evidence records, identifies
conflicting signals, and generates a consolidated report with data limitations.
Scenario calculations run through a separate on-demand LangGraph so hypothetical
inputs do not silently alter the standard research report. Agent
results and the report are saved to the existing SQLite database; signed-in
users can review recent reports at `GET /api/research/history` and retrieve a
specific saved report at `GET /api/research/reports/{task_id}`. Saved tickers are
available at `GET /api/stocks/saved`, can be added with `POST /api/stocks/saved`
using `{"symbol":"AAPL"}`, and removed with `DELETE /api/stocks/saved/{symbol}`.
The dashboard offers persistent saved-stock shortcuts and opens previous reports.
The research report can be downloaded directly as a Markdown file, including its
fundamental, technical, risk, news, source, and limitation details. **Save as PDF**
opens the browser print dialog; select the browser's PDF destination to export.
The API initializes missing SQLite
tables on startup and supports the existing `ticker` column in older saved-stock
databases. The canonical schema is in `stock_research_schema.sql`. Individual
agent endpoints remain available for focused testing and accept
`{"symbol":"AAPL"}` at `POST /api/agents/fundamental`,
`/api/agents/technical`, `/api/agents/news` (also `/api/agents/news-sentiment`),
or `/api/agents/risk`. Individual agent results are stored as JSON in
`agent_results` and linked to `research_tasks`; consolidated reports are stored
in `research_reports`, and news sources are saved to `source_documents`. Input
and output contracts are defined in `backend/app/schemas.py`.
Company lookup is available at `GET /api/stocks/search?q=Apple` and returns
matching symbols, company names, exchange, and instrument type.

Authenticated intelligence APIs include `GET /api/anomalies`,
`GET /api/relationships/{symbol}`, `POST /api/scenarios/{symbol}`,
`GET /api/scenarios`, `GET /api/research/evidence/{task_id}`,
`GET /api/timeline/{symbol}`, `GET /api/predictions`,
`POST /api/predictions/evaluate` (with `{"symbol":"AAPL"}`), and
`GET`/`PUT /api/preferences`. Startup creates the added tables idempotently
and records the applied intelligence schema version in `schema_migrations`.
Both root database schema files include the new DDL.

The current project database is SQLite (`stock_research.db`), retained for
compatibility with local development. PostgreSQL is supported for deployment:
set `STOCK_RESEARCH_DATABASE_URL` (or `DATABASE_URL`) to a PostgreSQL connection
URL such as `postgresql://user:password@host:5432/stock_research`. The same
authentication, research history, agent output, source, and report APIs use that
database, and the backend initializes its tables on startup. PostgreSQL DDL is
also available in [stock_research_postgresql_schema.sql](./stock_research_postgresql_schema.sql).
Existing SQLite data is not automatically copied; migrate it before switching
the configured database URL.

## Validate and test

Run the independently checked calculations, agents, API contracts, provider
failure behavior, and SQLite persistence tests:

```powershell
Push-Location backend
python -m pytest -q
Pop-Location
```

The API also exposes a `Server-Timing` response header with backend processing
time in milliseconds. Use browser developer tools or capture response headers
while calling `POST /api/research` to measure an authenticated end-to-end
research request. This excludes browser rendering and cannot separate provider
latency from application processing.

## Deploy on Render for free (temporary database)

Render currently offers free Static Sites, web services, and PostgreSQL, with
important limits ([official free-plan details](https://render.com/docs/free)).
A free web service sleeps after 15 minutes without traffic
and can take about a minute to wake. A free PostgreSQL database is limited to
1 GB, has no backups, and expires 30 days after creation; after a further
14-day grace period, Render deletes it. Therefore this setup can demonstrate
the full application at $0, but it cannot provide durable production data
forever without paying for or migrating the database. Keep usage within the
free quotas; if you need to avoid overage charges, do not add a payment method.

### 1. Create Render PostgreSQL

In Render, choose **New > PostgreSQL**, select **Free**, and select the same
region you will use for the backend. When the database is ready, copy its
**Internal Database URL**. Do not put it in GitHub or the frontend.

The FastAPI app creates its PostgreSQL tables and records the
`001_intelligence_layer` migration on startup. Do not execute the SQLite schema
against PostgreSQL. The PostgreSQL schema reference is
[`stock_research_postgresql_schema.sql`](./stock_research_postgresql_schema.sql).
The existing local SQLite data is not migrated; the Render database starts
empty.

### 2. Create the FastAPI Web Service

Choose **New > Web Service**, connect this repository, and use:

| Render setting | Value |
|---|---|
| Name | `multi-agent-stock-research-api` (or another available name) |
| Branch | `main` |
| Root Directory | Leave blank (repository root) |
| Runtime | Docker |
| Dockerfile Path | `backend/Dockerfile` |
| Docker Build Context Directory | `.` (repository root) |
| Plan | Free |
| Health Check Path | `/api/health` |
| Build Command | Leave blank (Render builds the Dockerfile) |
| Start Command | Leave blank (the Dockerfile starts Uvicorn) |

Add these **Environment** variables to the backend service:

| Key | Value |
|---|---|
| `STOCK_RESEARCH_DATABASE_URL` | The database's Internal Database URL from step 1 |
| `JWT_SECRET_KEY` | A unique random secret of at least 32 bytes; create it in the Render dashboard |
| `COOKIE_SECURE` | `true` (sets `Secure` and `SameSite=None` for HTTPS credentialed cross-origin requests) |
| `CORS_ALLOWED_ORIGINS` | After step 3, the exact Static Site origin, e.g. `https://your-site.onrender.com`, without a trailing slash |

Render sets `PORT` automatically. The backend Dockerfile listens on this port
(default `10000`); do not set `PORT` in Render. Docker Compose explicitly uses
port `8000` locally.

### 3. Create the React Static Site

Choose **New > Static Site**, connect the same repository, and set:

| Render setting | Value |
|---|---|
| Branch | `main` |
| Root Directory | `frontend` |
| Build Command | `npm ci && npm run build` |
| Publish Directory | `dist` |

Add this build-time variable:

| Key | Value |
|---|---|
| `VITE_API_URL` | The backend's public HTTPS URL, e.g. `https://multi-agent-stock-research-api.onrender.com`, without a trailing slash |

After Render gives the Static Site its URL, set the backend
`CORS_ALLOWED_ORIGINS` to exactly that HTTPS origin and redeploy the backend.
Do not use `*`: the API allows credentialed requests. The frontend sends the
session cookie, and `COOKIE_SECURE=true` sets an HTTPS-only `SameSite=None`
cookie for credentialed requests between the separate Render origins. `VITE_API_URL`
is public browser configuration, not a secret; never put credentials in any
`VITE_*` variable. Changing it requires rebuilding the Static Site.

When `VITE_API_URL` is unset, local Vite development still uses the `/api`
proxy to `127.0.0.1:8000`. The Render Static Site does not use
`frontend/Dockerfile` or `frontend/nginx.conf`; keep those files for the local
Docker Compose setup.

## Container deployment

The project includes a Docker Compose stack for the frontend, API, and
PostgreSQL. Authentication uses seven-day, signed JWT cookies backed by
server-side session records for logout/revocation. Set `JWT_SECRET_KEY` to a
random secret of at least 32 bytes and never commit it. Install Docker Desktop,
copy `.env.example` to `.env`, and set random `POSTGRES_PASSWORD` and
`JWT_SECRET_KEY` values (PowerShell examples:
`python -c "import secrets; print(secrets.token_hex(32))"`). Start the stack with:

```powershell
Copy-Item .env.example .env
docker compose up --build -d
```

The dashboard is served at `http://localhost:8080` by default, and the API is
proxied through the same origin. PostgreSQL data is kept in the named
`postgres_data` volume. The compose stack is a deployable container baseline,
not a cloud deployment. In production, place it behind an HTTPS-terminating
proxy, set `COOKIE_SECURE=true`, and configure `CORS_ALLOWED_ORIGINS` with the
exact trusted origins (comma-separated, no wildcard). The database URL is
assembled from the `POSTGRES_*` settings; use a URL-safe database password or
percent-encode reserved characters when configuring a managed PostgreSQL URL.

See [MILESTONE_4_EVALUATION.md](./MILESTONE_4_EVALUATION.md) for what is
implemented, validation evidence, measurement limits, and remaining deployment
work.

## Run locally

1. Start the API from the project root:

   ```powershell
   $env:JWT_SECRET_KEY = python -c "import secrets; print(secrets.token_hex(32))"
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r backend\requirements.txt
   uvicorn app.main:app --app-dir backend --reload
   ```

   Keep the generated value in the same terminal while the API is running.
   For production, use a persistent secret manager value so existing login
   sessions remain valid across restarts.

2. In a second terminal, start the React app:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

3. Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

## Test an agent endpoint

Register or sign in through the app first, then use the browser's authenticated
session or Swagger UI at `http://127.0.0.1:8000/docs`. In PowerShell, an API
client can also retain the login cookie and call a single agent:

```powershell
curl.exe -c cookies.txt -H "Content-Type: application/json" `
  -d '{"email":"analyst@example.com","password":"research-pass-123"}' `
  http://127.0.0.1:8000/api/auth/login

curl.exe -b cookies.txt -H "Content-Type: application/json" `
  -d '{"symbol":"AAPL"}' http://127.0.0.1:8000/api/agents/technical
```

The endpoints available for individual testing are `/api/agents/fundamental`,
`/api/agents/technical`, `/api/agents/news-sentiment`, and `/api/agents/risk`.

The backend uses `stock_research.db` in the project root by default. To use a
different database file, set `STOCK_RESEARCH_DB` before starting the API.
For HTTPS deployments, set `COOKIE_SECURE=true` so the session cookie is sent
only over HTTPS.
