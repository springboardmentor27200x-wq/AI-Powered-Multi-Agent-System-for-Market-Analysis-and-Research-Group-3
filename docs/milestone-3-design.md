# Milestone 3: LangGraph Supervision and Saved Reports

## Workflow

The authenticated `POST /research/tasks` endpoint invokes a LangGraph `StateGraph` in `backend/app/analysis/supervisor.py` synchronously in the request. The graph creates a running task, prepares shared market/provider inputs, routes through the fundamental, technical, news, and risk agent nodes, validates the combined Pydantic output, fetches a price snapshot, builds the report, and persists all results. Conditional edges retry preparation, invalid combined agent outputs, and price snapshot failures up to three total attempts. Unrecoverable stage errors mark the task failed and return an API error. An outer exception handler also marks the already-created task failed if an unexpected exception escapes any graph node.

Agent nodes use the deterministic Milestone 2 functions. The report builder detects opposing RSI/MACD readings and records them as `conflicting_findings` for reviewer attention; it does not choose a winner or make buy/sell recommendations. Partial and unavailable agent outputs remain visible in the report along with limitations and data sources.

## Persistence and API

`POST /research/tasks` creates a task and report. Authenticated `GET /research/tasks?limit=20` lists the current user's tasks, and `GET /research/tasks/{task_id}` retrieves one task with its agent results and report. News articles are deduplicated by URL before persistence. The API continues to return the report and agent result structure used by the dashboard.

SQLAlchemy reads `DATABASE_URL` from `backend/.env`. PostgreSQL URLs use the psycopg 3 driver (including standard `postgres://` and `postgresql://` forms); `backend/.env.example` shows a local PostgreSQL URL. Start the local database with `docker compose up -d postgres`, copy the example file to `backend/.env`, and set its URL. SQLite remains the fallback for local development and deterministic tests. Startup creates missing tables with `create_all` and applies the legacy PostgreSQL agent-result status constraint adjustment. This is not a general migration system: deployments with future schema changes need versioned migrations (for example Alembic) before upgrading existing databases.

Agent result rows preserve the agent outcome statuses (`completed`, `partial`, `unavailable`, and `failed`) as well as workflow lifecycle statuses. PostgreSQL startup upgrades the earlier status check constraint so reports with partial or unavailable agents can be saved.

## Verification

`backend/tests/test_milestone3.py` covers completed workflow persistence, source deduplication, bounded retries, preparation and unexpected agent-node failure recording, conflict detection, graph nodes, and valid partial/unavailable agent-result statuses. The automated suite stubs market and news calls and runs against in-memory SQLite. A separate local PostgreSQL 17 check created a research task and confirmed it could be listed and reopened through the authenticated API; provider calls were stubbed for this check. Live external provider availability remains outside this verification. Because the endpoint runs the workflow synchronously, large ranges or slow providers can hold the HTTP request open; background job execution is a future scalability improvement rather than part of the current workflow contract.
