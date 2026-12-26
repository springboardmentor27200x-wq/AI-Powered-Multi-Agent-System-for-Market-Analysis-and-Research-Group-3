# EquityLens — Deployment, Portability & Operations Guide

**Release Candidate:** `equitylens-v1.0.0-rc1`  
**Deployment Status Notice:** Local host single-worker operation and local Docker Compose containerization ([DOCKER.md](DOCKER.md)) are implemented and verified with offline/provider-disabled checks. **Azure cloud provisioning, remote container registries, production HTTPS/TLS termination, and CI/CD pipelines remain pending (`Phase 6B+`).**

---

## 1. Supported Runtime Topology (`--workers 1`)

EquityLens runs reliably **only** as a **single backend ASGI worker (`--workers 1`, `--reload` disabled in operation)** paired with a single PostgreSQL primary database:

- `UVICORN_WORKERS=1` is validated by `validate_single_worker_runtime()` (`/api/v1/ready` returns `503 not_ready` if incompatible `WEB_CONCURRENCY > 1` or schema mismatch is detected).
- Process-local primitives (`GEMINI_CONCURRENCY_SEMAPHORE`, `HybridScheduler`, `_stock_locks`, `SlidingWindowRateLimiter`, `workflow_snapshots`, `PasswordRecoveryDispatcher`) cannot safely coordinate across multiple OS processes or replicas without externalizing state to Redis/worker queues.

---

## 2. Local Deployment & Migration Procedure

### 2.1 Environment Variables (`backend/.env.example`)
58 environment settings govern the application (`backend/app/core/config.py`). Key overrides:
- **Database:** `DATABASE_URL` (PostgreSQL 15+ DSN; never default `postgres:postgres@` in production)
- **Security & Origins:** `ENVIRONMENT`, `DEBUG`, `CORS_ORIGINS`, `FRONTEND_BASE_URL`, `COOKIE_SECURE`, `COOKIE_SAMESITE`
- **AI & Providers:** `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-3.5-flash-lite`), `GEMINI_FALLBACK_MODELS`, `GEMINI_TIMEOUT_SECONDS=15`, `GEMINI_RPM_LIMIT=15`, `GEMINI_RPD_LIMIT=500`, `GEMINI_DAILY_TOKEN_BUDGET=500000`, kill switches (`GEMINI_ENABLED`, `MARKET_DATA_PROVIDER_ENABLED`, `NEWS_PROVIDER_ENABLED`, `DOCUMENT_SCRAPER_ENABLED`)
- **Email Recovery:** `EMAIL_DELIVERY_MODE` (`disabled`, `smtp`, or `test`), `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS`, `SMTP_USE_SSL`, `PASSWORD_RESET_ENABLED`
- **Access Governance:** `PUBLIC_REGISTRATION_ENABLED`, `ACADEMIC_DEMO_MODE`, `UVICORN_WORKERS=1`

### 2.2 Non-Destructive Database Migration & Mandatory Backup Policy
- **Separate Credential Files:** Store operational runtime credentials (`equitylens_app`) in ignored `backend/.env`; store `equitylens_migrator` maintenance credentials and explicit `EQUITYLENS_TEST_DATABASE_URL` (`equitylens_test`) credentials separately in owner-restricted recovery directories — never inside normal application runtime `.env` or Git.
- **Mandatory Backup Before Changes:** Capture a fresh timestamped `pg_dump -Fc` backup outside the repository prior to migrations, destructive verification phases, or major releases; verify SHA-256 checksums and rehearse restoration into a disposable database.
- **RPO / RTO & PITR Disclosure:** Without continuous archived WAL + base backups (`archive_mode = off`), RPO matches the interval since the latest verified `pg_dump` snapshot.
- **Stop Conditions:** Stop immediately and escalate to the system owner on any process/session conflict, backup checksum mismatch, schema compatibility failure, or unexpected row-count/fingerprint discrepancy.
```powershell
# 1. Capture and verify custom-format PostgreSQL backup as equitylens_migrator before upgrades
pg_dump -Fc -U equitylens_migrator -f stock_analyst_backup.dump stock_analyst
pg_restore --list stock_analyst_backup.dump

# 2. Apply version-controlled Alembic migrations under controlled maintenance credentials (never alembic stamp blindly)
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head

# 3. Verify readiness & schema revision via /api/v1/ready
```
*(If rolling back, prefer restoring the pre-upgrade PostgreSQL backup and recreating cluster roles/grants cleanly after owner confirmation rather than running destructive schema drops against populated data.)*

### 2.3 Startup Commands
```powershell
# Backend ASGI (Windows / Linux local single-worker operation)
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --workers 1

# Frontend static bundle (Vite)
cd frontend && npm run build
```

---

## 3. Future Containerization & Cloud Readiness Checklist (`PENDING`)

1. **Docker & Linux Font Support (`fonts-dejavu-core` — Locally Verified in [DOCKER.md](DOCKER.md)):**
   - Root multi-stage `Dockerfile` + `compose.yaml` install `fonts-dejavu-core` (`/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf`), run non-root (`appuser` / `nginx`) with `--workers 1` and separate `equitylens_migrator` vs `equitylens_app` roles, and verified Unicode `₹` rendering in Linux PDF exports under provider-disabled local testing. Azure cloud container deployment and live-provider cloud benchmarking remain pending.
2. **Reverse Proxy & HTTPS (`NOT VERIFIED`):**
   - Serve built `frontend/dist/` via Nginx/Caddy/CDN forwarding `/api/*` identically to FastAPI (`/api/v1`) on the same origin, with TLS termination, HSTS, `ENVIRONMENT=production`, `DEBUG=false`, `COOKIE_SECURE=true`, and HTTPS `FRONTEND_BASE_URL` / `CORS_ORIGINS`.
3. **External SMTP Relay (`NOT VERIFIED`):**
   - Configure authenticated TLS SMTP (`EMAIL_DELIVERY_MODE=smtp`, `SMTP_USE_TLS=true` or `SMTP_USE_SSL=true`) and verify live inbox delivery before enabling self-service reset in production.
4. **Estimated Resource Footprint (Measured on Windows Local Dev — Re-measure on Linux Containers):**
   - Windows ASGI process measured `196.3 MB` idle -> `222.2 MB` peak under workflow + PDF + concurrent Copilot load. Target minimum `512 MB` (`1 GB` recommended) RAM container, 1 vCPU, 1 container replica.
5. **Commercial Data Licensing Blocker (`yfinance`):**
   - `yfinance` / unofficial Yahoo Finance and RSS feeds prohibit commercial financial data redistribution; production commercial launch requires licensed exchange/financial vendor agreements.
