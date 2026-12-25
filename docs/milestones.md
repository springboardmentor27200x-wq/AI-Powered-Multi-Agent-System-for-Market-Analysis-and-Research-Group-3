# Project milestones

| Milestone | Evidence and verification |
| --- | --- |
| 1. Foundations | The original acceptance table below records the baseline. |
| 2. Specialists | [Specialist workflows](milestone2.md) and [calculation evaluation](evaluation.md) |
| 3. Supervision and reports | [LangGraph supervisor](../backend/app/services/supervisor.py), [recovery tests](../backend/tests/test_supervisor.py) and [report checks](../backend/tests/test_reporting.py) |
| 4. Dashboard | [Browser workflow](../frontend/e2e/research.spec.ts), [dashboard](../frontend/src/pages/Research.tsx) and [export](../frontend/src/lib/reportMarkdown.ts) |
| 4. Evaluation and deployment | [Reproducible results](evaluation.md), [local and production instructions](deployment.md) and [CI workflow template](ci.yml) |

## Live deployment

The [current guide](../README.md) covers the live directory, external feed adapter
and durable reports. See the [multi-user controls](multiuser.md) and
[search benchmark](load-testing.md) for capacity testing.

## Milestone 1 evidence table (historical)

The following measurements and commands describe the original coursework version.
The previous catalog, provider settings and cache behavior have since changed.

Every row maps a Milestone 1 evaluation criterion to the artefact that satisfies it
and the exact command that proves it. All commands run from the repository root
unless stated otherwise.

| # | Criterion (from the specification) | Artefact | Proof |
| --- | --- | --- | --- |
| 1 | Backend scaffolding completed | FastAPI app factory, `/api/health`, uniform error envelope, request-id logging, CORS allowlist, OpenAPI docs, `pyproject.toml` + `uv.lock` | `cd backend && uv run uvicorn app.main:app --port 8000` then `curl -s localhost:8000/api/health` and open `localhost:8000/docs` |
| 2 | Database schema finalized | Ten tables in `app/models.py`, one Alembic revision, ERD + rationale in `docs/schema.md` | `uv run alembic upgrade head && uv run alembic check` → `No new upgrade operations detected.` |
| 3 | Stock search and historical data retrieval functional | `/api/instruments/search`, `/api/instruments/{id}`, `/api/instruments/{id}/prices`, yfinance + fixture adapters, 12 h cache | `curl -s "localhost:8000/api/instruments/search?q=rel"` → `RELIANCE · NSE · INR`; `uv run python -m app.cli validate RELIANCE --exchange NSE` |
| 4 | Data validation checks implemented | Nine validation rules in `app/validation/ohlcv.py`, persisted as `data_quality_reports`, surfaced in the UI | `uv run pytest tests/test_validation.py -q` (23 rule-level tests); `uv run python -m app.cli validate RELIANCE --exchange NSE --json` |
| 5 | Frontend successfully communicates with the backend | Vite + React + TS + Tailwind app, cookie-based session, debounced search, Plotly chart, quality panel | `cd frontend && npm run build`; `npm run dev` then `curl -s localhost:5173/api/health` |
| — | Authentication (explicit user requirement) | Seven endpoints, Argon2id hashes, rotating hashed refresh tokens, login rate limit, ownership helper | `uv run pytest tests/test_auth.py tests/test_ownership.py -q` |
| — | Offline reproducibility | Committed fixtures + socket-blocking test harness | `uv run pytest -q` with the network disabled |

## Acceptance commands

```bash
cd backend
uv run alembic upgrade head
uv run alembic check
uv run python -m app.cli seed
uv run pytest -q            # 160 tests, no network
uv run ruff check .
```

```bash
cd frontend
npm run build               # tsc -b && vite build
```

## Measured results

| Metric | Value |
| --- | --- |
| Tests passing | 90 |
| Network calls during `pytest` | 0 (non-loopback sockets raise) |
| Instruments seeded | 50 (25 US, 25 India) |
| Recorded fixture rows | 1,236 (RELIANCE, TCS) and 1,255 (AAPL, MSFT) |
| Cold request, `live` mode (AAPL, 2Y) | 1.12 s — fetch, contract check, validation, insert |
| Cold request, `recorded` mode (RELIANCE, 2Y) | 34 ms — fixture replay, validation, insert |
| Warm request (cached) | 4-5 ms, no provider call |

Numbers above were measured on the development machine on 2026-11-11. Yahoo
Finance responded normally during measurement; latency depends on the provider, and
`TATAMOTORS.NS` was replaced by `TATASTEEL.NS` in the seed universe because Yahoo
no longer returns data for the post-demerger symbol.

## Deferred at the end of Milestone 1

| Deferred | Why |
| --- | --- |
| Agents, LangGraph, report generation | Milestone 2-3 scope; tables and provider Protocols already accommodate them |
| Watchlist endpoints | Table and unique constraint exist; endpoints land in Milestone 4 |
| PDF/Markdown export | Needs report content to export (Milestone 3) |
| Email verification, password reset | Require a transactional email provider; would be half-built on a free tier |
| PostgreSQL end-to-end verification | Docker is not installed on the development machine; DDL and migrations are written to be portable and only SQLite is claimed as verified |
| Exchange holiday calendar | Milestone 2 refinement; gaps are reported, never hidden |
