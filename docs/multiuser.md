# Concurrent research and request limits

The API uses the application database for queue admission and request counters.
Run `make db` before starting an updated API. PostgreSQL supports concurrent
report workers across processes. SQLite keeps one workflow writer per database
file for local development.

## Report submissions

A repeat `POST /api/research` for the same user, instrument, period and trimmed
question returns HTTP 202 with the existing task ID while that task is pending or
running. Repeating it after completion or failure starts a fresh task. Duplicate
submissions consume no additional report quota. The queue lock lasts through
admission and insertion only. Each worker takes a separate task lock during
execution, then releases it on completion or process exit.

| Backend setting | Default | Scope |
| --- | ---: | --- |
| `RESEARCH_WORKERS` | 2 | Concurrent report graphs per PostgreSQL API process, configurable from 1 to 4 |
| `RESEARCH_QUEUE_LIMIT` | 100 | Pending and running reports across all users and processes |
| `RESEARCH_USER_LIMIT` | 2 | Pending and running reports per account |
| `REPORTS_PER_HOUR` | 12 | New report tasks per account, including tasks that later fail |
| `BRIEFS_PER_MINUTE` | 6 | Interactive research requests per account |
| `MARKET_REQUESTS_PER_MINUTE` | 60 | Market data requests per account |
| `REGISTRATIONS_PER_HOUR` | 10 | Registration attempts per client IP |
| `LOGIN_REQUESTS_PER_MINUTE` | 30 | Login attempts per client IP |
| `LOGIN_RATE_LIMIT_ATTEMPTS` | 5 | Login attempts per email and IP, reset after successful login. Password changes use a separate counter per account. |
| `LOGIN_RATE_LIMIT_WINDOW_MINUTES` | 15 | Login and password change window |

Each fixed window starts on its first request. Counters persist across restarts
and expired windows reset on demand. Workers also prune old counters. Keep
forwarded client headers restricted to trusted proxies. Shared networks can put
several people under the same IP limit.

A 429 response includes `Retry-After` in seconds and a readable message.
`active_report_limit` and `queue_full` suggest when to check again. Capacity
depends on running work finishing. Poll an accepted task at
`GET /api/research/{task_id}` instead of resubmitting it.

Live workers and history queries exclude recorded tasks and older live runs
with recorded price evidence. This preserves older saved rows without presenting
them as current market data. Interrupted workflows resume from their persisted
checkpoints. If an external request succeeded immediately before a process
crashed, recovery can repeat that external call. Set provider budgets accordingly.

## Capacity planning and verification

Count all API processes when sizing the PostgreSQL connection limit. A graph
can use a task lock connection alongside three independent specialist sessions.
Reserve capacity for API traffic and migrations. Per-user limits help control
provider use, but they do not impose a global provider spending cap.

`cd backend && uv run pytest tests/test_multiuser.py` exercises concurrent
submissions, rate-window expiry, account isolation, restart persistence and
recorded-data filtering. A separate local PostgreSQL 17 check submitted 40
requests across four users before starting workers. They produced four distinct
task IDs. Two worker instances with two threads each ran all four tasks
concurrently exactly once, using a synchronized test function in place of
external research. A three-request budget admitted three of 20 parallel attempts.
This check measures coordination only. Live throughput depends on the data
providers, model latency and database capacity.
