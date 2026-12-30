# Milestone 4: Dashboard, Evaluation, and Deployment

## Database
Still MongoDB, as decided and documented in [MILESTONE3.md](MILESTONE3.md). No PostgreSQL work was done
for this milestone either.

## What was added
| Area | Where |
|---|---|
| Watchlist (saved stocks) | `frontend/src/pages/WatchlistPage.jsx`, a "Watch" toggle on the stock bar. Uses the Milestone 1 `/api/saved` endpoints, which existed but had no UI until now |
| Calculation-accuracy self-test | `backend/app/evaluation/calculations.py`: every indicator/ratio, checked live against a second, independent implementation |
| Citation coverage and correctness | `backend/app/evaluation/citations.py`: news articles with real links/dates; calculated findings checked against the metric they cite |
| System-wide metrics | `backend/app/evaluation/system.py`: agent completion rate, error recovery, response time, operational cost, report completeness - scoped to the signed-in user's own tasks |
| Evaluation page | `frontend/src/pages/EvaluationPage.jsx` |
| Request logging | `backend/app/main.py`, one structured line per request (method, path, status, duration) to stdout |
| Deployment | `frontend/Dockerfile`, `frontend/nginx.conf`, updated `docker-compose.yml`, `deploy/Caddyfile` + `deploy/docker-compose.https.yml` for HTTPS |

## Try it
```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m scripts.live_evaluate RELIANCE NSE
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Frontend: `cd frontend; npm run dev`. In the app: a star/"Watch" toggle sits next to the ticker on every
stock page; **Watchlist** and **Evaluation** are new items in the sidebar.

## Evaluation: how each brief metric is computed
| Brief's "Overall Evaluation Metric" | Where it's computed | Endpoint |
|---|---|---|
| Calculation accuracy | `evaluation/calculations.py`: SMA, EMA, RSI, MACD, volatility, max drawdown and several ratios, each checked against a second implementation on a fixed dataset | `GET /api/evaluation/calculations` |
| Citation coverage | `evaluation/citations.py`: share of news articles with a real link and date; share of calculated findings that name the metric(s) they come from | in `/api/evaluation/summary` -> `report_quality` |
| Citation correctness | same module: of findings that do cite a metric, do the numbers in the sentence match that metric's value? (reuses the Milestone 3 LLM-text guard's number-matching) | `report_quality.avg_finding_evidence_correctness` |
| Agent completion rate | `evaluation/system.py`, from each task's stored workflow document | `agent_completion` |
| Error recovery | share of agent runs that needed a retry and then succeeded or were partial | `error_recovery` |
| Response time | the supervisor's own `duration_ms` per task, averaged with min/max/p95 | `response_time_ms` |
| Operational cost | LLM token counts x price per million tokens, only if you set a price (see below); otherwise reported as "not configured", never guessed | `cost` |
| Report completeness | the report's own completeness score (`completed / planned`), averaged | `report_quality.avg_completeness_score` |

Evaluation is scoped to **your own** supervised research tasks (ones run through `/api/tasks/{id}/research`,
Milestone 3); a task run only through the older per-agent endpoints has no workflow record to read. To
see cost, set `ANTHROPIC_INPUT_COST_PER_MTOK` / `ANTHROPIC_OUTPUT_COST_PER_MTOK` in `.env` to your
model's current price per million tokens (check your provider's pricing page; left unset the cost shows
as "not configured" rather than an outdated guess).

## Known limitation: evidence coverage is partial by design
Not every "calculated" finding names the metric it comes from (`Finding.evidence`); findings that
combine several metrics into one sentence, or that summarise something not stored as a single metric
(like a count of news events), legitimately have none. The evidence-coverage figure reports this
honestly rather than crediting a finding that cites nothing - a 60-90% figure here is expected and not
a bug. News citation coverage is checked separately and should be 100% unless something has regressed.

## Deployment
```
docker compose up -d --build        # MongoDB + backend + frontend (nginx, same-origin /api proxy)
```
- The frontend image is static files served by nginx, which proxies `/api/*` to the `backend` container
  on the same Docker network (see `frontend/nginx.conf`). Browser and API are the same origin in this
  setup, so **CORS does not need to be configured for this path**; `CORS_ORIGINS` still matters for local
  development, where `npm run dev` (port 5173) calls the backend (port 8000) directly, cross-origin.
- **HTTPS**: `docker-compose.https.yml` adds a Caddy container in front of `frontend` for automatic
  Let's Encrypt certificates against a real domain name. Edit `deploy/Caddyfile` with your domain and
  email, then: `docker compose -f docker-compose.yml -f deploy/docker-compose.https.yml up -d --build`.
  **This has not been tested in this environment** (no network or domain available here) - verify it
  against your actual domain before relying on it.
- **Logging**: every request logs one line (method, path, status, duration) via Python's standard
  `logging`, controlled by `LOG_LEVEL`; `docker compose logs backend` shows it.
- **Secrets**: `JWT_SECRET` is required and has no default; generate one with
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Never commit a real `.env` file.
- **Access control**: unchanged from Milestones 1-3 - JWT on every route, and every task/report/evaluation
  query is scoped to the signed-in user (`user_id` on the Mongo query, not just hidden in the UI).

## Testing
108 backend tests (pytest). New in this milestone: `tests/test_evaluation.py` (self-test determinism,
citation coverage/correctness including a deliberately-injected wrong number, and system aggregation
against a real database of runs) and `tests/test_evaluation_api.py`, which includes one true end-to-end
test: register -> create a task -> run the supervised workflow through the real HTTP API -> read the
report -> confirm `/api/evaluation/summary` reflects exactly that run. The project contains no automated frontend or browser tests.

## Known limits
- Evaluation is computed on demand (no scheduled job or history-over-time chart); only the current
  snapshot across your recent tasks is shown.
- Cost tracking only covers the planner and executive-summary LLM calls; there is no per-call cost log,
  only the per-task token totals already recorded by the supervisor.
- The citation-correctness check is text-pattern based (see `evaluation/citations.py`'s exceptions for
  indicator window names and confidence-level labels like "95% VaR"); a sufficiently unusual sentence
  could still produce a false positive or negative.
- HTTPS via Caddy is provided as a template, not verified end-to-end here.
