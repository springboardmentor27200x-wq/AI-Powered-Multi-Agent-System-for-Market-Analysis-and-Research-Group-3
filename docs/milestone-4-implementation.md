# Milestone 4: Integration, Evaluation, and Deployment

## Implemented application scope

The existing dashboard integrates stock search, historical price and indicator charts, financial metrics, news, risk findings, supervised report generation, research history, saved stocks, and Markdown/print export. Watchlist entries open their stock directly in a new dashboard tab. The dashboard is configured with `VITE_API_BASE_URL` and the backend limits browser access through `FRONTEND_ORIGINS`.

## Local deployment stack

Docker Compose now runs PostgreSQL, the FastAPI backend, and a production-built React frontend served by Nginx. PostgreSQL health gates backend startup; backend health gates frontend startup. Nginx serves the React entry point for direct SPA routes such as `/dashboard?symbol=...`.

The backend `/health` endpoint performs a lightweight database query and returns HTTP 503 when the database is unavailable. Compose uses this readiness check before starting the frontend.

For a local run:

1. Set `APP_SECRET_KEY` to a random value of at least 32 characters in the shell or a root `.env` file. Put optional provider keys (`NEWSDATA_API_KEY`, `GROQ_API_KEY`) there as needed. Do not commit `.env` files.
2. Run `docker compose up --build` from the repository root.
3. Open `http://localhost:8080`; the API health endpoint is `http://localhost:8010/health`.
4. To stop the services while retaining local database data, run `docker compose down`. Removing the named volume deletes local database data.

For a hosted deployment, set a strong unique PostgreSQL password and application secret, set `FRONTEND_ORIGINS` to the exact HTTPS frontend origin, and build the frontend with `VITE_API_BASE_URL` set to the public HTTPS API origin. TLS termination and certificate renewal must be configured by the hosting platform or reverse proxy. The local Compose file exposes development ports and is a reproducible container stack, not a hosted production deployment.

## AWS deployment

The project is deployed in Mumbai on Amazon Lightsail. A 2 GB Ubuntu instance runs the root Docker image and keeps the SQLite database on its attached disk. A Lightsail Nano container service provides the public HTTPS endpoint and forwards traffic through a protected Nginx gateway to the app instance. The AWS generated endpoint is documented in `docs/aws-lightsail-deployment.md`.

The current plans list the app instance at $12/month and the Nano gateway at $7/month, for a base total of about $19/month before applicable taxes or transfer overages. This is a single-server demo setup without automatic database backups. The NewsData.io key is configured on the live app; Groq chat requires `GROQ_API_KEY`. The ECS Express Mode and RDS setup in `docs/aws-ecs-express-deployment.md` remains an alternative for a managed PostgreSQL deployment; estimate its resources separately before provisioning.

Every backend response includes `X-Response-Time-Ms` and `Server-Timing` headers. Completed supervised reports also persist `performance.workflow_duration_ms` inside their report JSON. Reports include a source catalog with URLs and retrieval timestamps; generated factual claims carry source IDs. Generate an operational summary for the latest tasks with `python -m app.evaluation --limit 100` from `backend`; the JSON includes completion rate, partial/failed tasks, median/p95 workflow time, news attribution metadata coverage, and the fraction of claims with resolvable source links. It deliberately leaves provider cost blank because billing data is not available to the application. Link coverage does not score whether the source substantiates its claim.

## Evaluation procedure and record

Run deterministic backend tests and the frontend production build before recording a release candidate:

```powershell
cd backend
python -m pytest
cd ..\frontend
npm run build
```

For an end-to-end manual run, register and sign in; research a stock; inspect the price chart, metrics, news, and risk output; generate and reopen a saved report; add a stock to the watchlist and open it in a new tab; export Markdown and use Print / PDF; then repeat with an invalid or unavailable symbol and with an unavailable optional provider. Record date, commit/revision, environment, and any provider conditions. Automated tests should stub external provider calls.

| Measure | Recording method | Result |
|---|---|---|
| Task completion rate | `python -m app.evaluation --limit N`; completed tasks divided by sampled tasks, with partial reports and failures listed separately | Available from persisted workflow data |
| Response time | `X-Response-Time-Ms` for total HTTP time; persisted `performance.workflow_duration_ms` for workflow time; report median and p95 | Available from response headers and persisted workflow data |
| Cost per task | Sum actual metered provider/LLM charges for the sample divided by attempted tasks; report zero or unavailable explicitly when no billable provider is used | Pending run |
| Calculation correctness | Compare deterministic ratios and indicators with independent reference calculations in the milestone test suite | Covered by Milestone 2 calculation tests; rerun for release |
| Citation coverage and correctness | Run the evaluation CLI for resolvable-link coverage, then review each factual claim and mark whether its linked source supports it; report supported claims / factual claims and unsupported citations / citations checked | Link coverage available; correctness pending manual sample |
| Failure recovery | Exercise provider failures and malformed/incomplete agent outputs; record completed, partial, unavailable, and failed outcomes | Covered in existing milestone tests; rerun for release |

Do not infer citation correctness from the presence of a URL alone. Keep the sample size and scoring decisions with the results so the evaluation can be repeated.

## Known deployment constraints

- The research workflow runs synchronously and can hold a request open while providers respond.
- Startup uses SQLAlchemy `create_all`; it does not migrate existing databases. Add versioned Alembic migrations before changing persisted models in a hosted database.
- External market, news, and LLM providers can be unavailable, delayed, rate limited, or stale.
- Hosting account, domain, TLS, and managed database credentials are deployment-specific and are not represented by this local Compose stack.
