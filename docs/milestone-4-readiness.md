# Milestone 4 Readiness

## Current architecture

- FastAPI routers own HTTP validation and authentication. Analysis calculations and the LangGraph workflow live under `backend/app/analysis`.
- SQLAlchemy models and database initialization live under `backend/app/db`. The current startup uses `create_all`, which creates missing tables but does not migrate existing databases.
- React/Vite owns the dashboard. Set `VITE_API_BASE_URL` to point it at the backend; allowed browser origins are configured with `FRONTEND_ORIGINS`.
- Market and news providers are external and may be delayed, throttled, or unavailable. Provider failure handling should preserve usable cached data and make data freshness visible.

## Safe extension sequence

1. Define the Milestone 4 feature scope, acceptance criteria, and API/data contracts before implementation.
2. Add versioned Alembic migrations before changing persisted models. Keep migration and rollback steps with each schema change.
3. Add a service module for new business logic; keep routes focused on validation, authorization, and response mapping.
4. Extend the existing report and agent result structures when practical. Avoid a second database or parallel history store.
5. Add deterministic backend tests for calculations, provider failure paths, authorization, and migration behavior. Stub external providers in automated tests.
6. Build the frontend against the configurable API URL and verify loading, empty, stale, error, and success states.
7. Run backend tests and the frontend production build before marking a feature complete.

## Existing constraints to revisit

- The supervised research endpoint runs synchronously; background jobs may be needed if Milestone 4 increases runtime.
- SQLite is the local fallback and PostgreSQL is supported. Schema changes need migrations rather than relying on `create_all`.
- Yahoo Finance and NewsData.io do not provide guaranteed availability or freshness. Preserve source names, retrieval timestamps, and clear unavailable states.
