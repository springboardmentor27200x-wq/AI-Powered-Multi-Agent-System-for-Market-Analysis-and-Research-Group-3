# EquityLens — Local Docker Containerization & Portability Guide

**Target Topology:** Single-worker FastAPI backend (`--workers 1`) + Unprivileged Nginx SPA & same-origin reverse proxy + Isolated PostgreSQL 16 container (`compose.yaml`, project `equitylens_phase6a`).  
**Scope Notice:** Local Docker containerization (`http://127.0.0.1:8080`) has been built and verified offline using deterministic provider-disabled fixtures (`11/11` checks). **Azure container deployment, CI/CD pipelines, live Gemini container tests, and production HTTPS termination remain pending (`Phase 6B+`).**

---

## 1. Verified Container Topology

| Service | Base Image / Target | Non-Root User | Exposed Port | Role & Responsibility |
|---|---|---|---|---|
| `postgres` | `postgres:16-alpine` | `postgres` (init creates `equitylens_migrator` & `equitylens_app`) | Internal only (`5432`, no host bind) | Dedicated isolated database (`equitylens_docker_db`) stored on named volume `equitylens_phase6a_pgdata` |
| `migrate` | `Dockerfile` (`backend`) | `appuser` (`10001`) | None (`profiles: ["migrate"]`) | Explicit one-shot maintenance runner (`docker/migrate_and_verify.py`) verifying DB identity & connecting strictly as `equitylens_migrator` |
| `backend` | `Dockerfile` (`backend`, `python:3.13-slim` + `fonts-dejavu-core`) | `appuser` (`10001`) | Internal `8000` only | Single ASGI worker (`uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --workers 1`, no `--reload`) connecting strictly as DML-only `equitylens_app` |
| `frontend` | `Dockerfile` (`frontend-builder` Node 22 -> `nginx:1.27-alpine`) | `nginx` (`101`) | `127.0.0.1:8080:8080` (localhost only) | Serves production Vite bundle (`try_files` SPA routing, security headers) and proxies `/api/*` on same origin to `http://backend:8000` |

---

## 2. Database Role Separation & Safe Startup Sequence

1. **No Implicit DDL:** Runtime `backend` startup validates the schema revision (`0012_password_reset_tokens`) via `verify_database_schema()` without calling `Base.metadata.create_all()` or running migrations automatically. If migrations have not run yet, `/api/v1/health` returns HTTP `200` and `/api/v1/ready` fails closed with HTTP `503` (`SCHEMA_UNINITIALIZED` or `REVISION_MISMATCH`).
2. **Three Separate Database Roles:**
   - `db_bootstrap` (`POSTGRES_USER` during first-time container volume initialization only; never passed to `backend` or `frontend`).
   - `equitylens_migrator` (`NOSUPERUSER`, schema/table owner used exclusively by the explicit `migrate` service).
   - `equitylens_app` (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, application DML only, `SELECT`-only on `alembic_version`, denied `CREATE TABLE` / `DELETE FROM alembic_version`).
3. **Host Database Protection:** Never connect Docker containers to the host operational `stock_analyst` database or bind-mount host PostgreSQL data directories.

---

## 3. Running, Stopping & Preserving Data Locally

```powershell
# 1. Create local git-ignored env file from template with unique generated local passwords
Copy-Item .env.docker.example .env.docker

# 2. Build images cleanly (.dockerignore excludes .env, .venv, node_modules, dumps, and phase reports)
docker compose --env-file .env.docker build backend
docker compose --env-file .env.docker build frontend

# 3. Start PostgreSQL and run migrations explicitly as equitylens_migrator
docker compose --env-file .env.docker up -d --wait postgres
docker compose --env-file .env.docker --profile migrate run --rm migrate

# 4. Start backend and Nginx reverse proxy on http://127.0.0.1:8080
docker compose --env-file .env.docker up -d backend frontend

# 5. Safe shutdown preserving the named database volume (do NOT pass -v unless discarding local test data intentionally)
docker compose --env-file .env.docker down
```

Verify readiness cleanly via `http://127.0.0.1:8080/api/v1/health` and `http://127.0.0.1:8080/api/v1/ready`.

---

## 4. Verification Scope, Preliminary Resources & Cloud Caveats

- **Provider-Disabled Local Verification:** Phase 6A container acceptance (`11/11` checks, including SPA refresh, HttpOnly/CSRF/Origin, search, 4 agents, LangGraph workflow persistence, `DejavuSans` Unicode `₹` PDF export, Copilot deterministic fast path, and full restart persistence) ran offline against synthetic container fixtures with `GEMINI_ENABLED=false` and external collectors disabled. Live Gemini and external market/news API execution inside containers remain to be benchmarked separately.
- **Preliminary Local Resource Measurements (Windows Docker Desktop WSL2, NOT Cloud Sizing):**
  - Final image sizes: `backend` `811 MB` (`419.55 MiB` Python site-packages including `pandas`, `numpy`, `curl_cffi`, `sqlalchemy`, `google-genai`, `langgraph`, `reportlab`, `pillow`), `frontend` `76.3 MB`.
  - Measured 3-container memory (`docker stats`): `~206.3 MiB` idle (`frontend 7.98 MiB`, `backend 175.1 MiB`, `postgres 23.23 MiB`) -> `~224.8 MiB` peak during workflow + PDF export (`frontend 8.58 MiB`, `backend 188.4 MiB`, `postgres 27.85 MiB`), `0` OOMs. Detailed cloud sizing awaits Phase 6B.
- **Local HTTP vs. Future Production HTTPS:** Local Docker uses `http://localhost:8080` / `http://127.0.0.1:8080` with `ENVIRONMENT=development` and `COOKIE_SECURE=false`. Future Azure deployment requires TLS termination, `ENVIRONMENT=production`, `DEBUG=false`, `COOKIE_SECURE=true`, HTTPS `FRONTEND_BASE_URL` / `CORS_ORIGINS`, secret-store injection, TLS SMTP relay, and `--workers 1` (`1` replica).
