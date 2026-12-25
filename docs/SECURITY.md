# EquityLens — Security Architecture & Responsible Deployment

**Release Candidate:** `equitylens-v1.0.0-rc1`  
**Security Posture Disclaimer:** EquityLens implements standard application security controls suitable for a research/academic web platform and audited staging review; it has **not** undergone formal external penetration testing or production security certification.

---

## 1. Authentication, Password Hashing & Session Handling

- **Password Hashing (`auth_service.py`):** Uses open-source **Argon2id** (`argon2-cffi 25.1.0`) with enforced password complexity validation on registration, reset, and authenticated password updates.
- **Server-Side Sessions (`UserSession`):** Generates opaque high-entropy session tokens stored in PostgreSQL as SHA-256 `token_hash` digests (`AUTH_SESSION_COOKIE_NAME="equitylens_session"`, `HttpOnly=True`, `COOKIE_SAMESITE="lax"`, `SESSION_EXPIRE_HOURS=24`, `COOKIE_SECURE=true` required in production HTTPS).
- **Authorization & Multi-User Isolation (`deps.py`):** Every user-scoped resource (selected equity, search history, watchlist, specialist results, comprehensive workflows/reports, PDF exports, Copilot conversations) verifies server-derived `current_user.id`. Admin endpoints enforce `require_admin`.

---

## 2. CSRF, Origin Validation & HTTP Security Headers

- **Strict Same-Origin Check (`verify_origin` in `deps.py`):** Enforces exact `(scheme, host, port)` validation against allowed frontend/CORS origins, rejects `Origin: null` and missing `Origin`/`Referer` headers on state-changing requests, and validates `FRONTEND_BASE_URL` on public recovery routes prior to body parsing.
- **CSRF Double-Submit Protection:** Authenticated `POST`/`PUT`/`PATCH`/`DELETE` routes require matching `X-CSRF-Token` headers matching the authenticated `UserSession.csrf_token`.
- **Security Headers (`main.py` & `frontend/vite.config.js`):** Injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store, no-cache, must-revalidate` on `/api/v1/auth/*`, paired with `<meta name="referrer" content="strict-origin-when-cross-origin" />` in `frontend/index.html`.
- **Sanitized Error Responses (`HARD-04`, `HARD-13`, `HARD-13A`):** Production/API error handlers strip raw database tracebacks and field passwords (`error_code` + short `correlation_id`), and `ErrorBoundary.jsx` gates raw JS error text strictly behind `import.meta.env.DEV`.

---

## 3. Password Recovery & Rate Limiting

- **Non-Enumerating Recovery (`W1-SEC-01`):** `/api/v1/auth/forgot-password` delegates token creation and email dispatch to a bounded stdlib background queue (`PasswordRecoveryDispatcher`, `maxsize=64`, bounded workers `2`, job max-age `120s`), returning uniform responses regardless of account existence and failing closed (`503`) when `EMAIL_DELIVERY_MODE="disabled"`.
- **Reset Link Hygiene (`ResetPasswordPage.jsx`):** Uses URL fragment tokens (`#token=...`) cleared from browser history (`window.history.replaceState`) on mount so tokens are not sent in HTTP `Referer` or server access logs, locks `User` rows (`FOR UPDATE`) during reset, revokes all active `UserSession` rows, and clears login lockouts upon password rotation.
- **Abuse Controls:** Bounded-LRU `SlidingWindowRateLimiter` protects login attempts (`5` per `300s`), demo spam cooldowns, manual equity refreshes (`60s` per-stock cooldown, `10` user triggers / `300s`, max `3` concurrent), and Copilot queries.

---

## 4. Secret Management & AI Prompt Safety

- **Zero Secrets in Git:** Active secrets (`GEMINI_API_KEY`, PostgreSQL `DATABASE_URL`, `SMTP_PASSWORD`) reside strictly in ignored local `backend/.env` or future cloud secret managers. Startup checks (`validate_production_security()` in `config.py`) fail fast if `ENVIRONMENT="production"` has `DEBUG=true`, `COOKIE_SECURE=false`, wildcard `CORS_ORIGINS`, non-HTTPS `FRONTEND_BASE_URL`, or default `postgres:postgres@` credentials.
- **AI Privacy & Prompt Injection Fencing (`provider_governance.py`):** Outbound Gemini prompts strip PII/keys (`scrub_sensitive_text`), enforce bounded quotas (`15 RPM`, `500 RPD`, `500k` tokens/day, `BoundedSemaphore(2)`), and fence external web/news excerpts inside `<untrusted_external_evidence>` tags.

---

## 5. Known Security & Architecture Limitations

1. **`HARD-09` Registration Email Enumeration (`DEFERRED WITH JUSTIFICATION`):** `/api/v1/auth/register` continues returning HTTP `409 Conflict` when `PUBLIC_REGISTRATION_ENABLED=true` for interactive UX; can be closed via invite-only mode (`PUBLIC_REGISTRATION_ENABLED=false`) or email-verified opaque signup later.
2. **Process-Local State (`HARD-14`):** Auth/refresh limiters, queued reset jobs, and workflow snapshot tracking operate strictly inside a single Python process (`--workers 1`, single replica).
3. **Production Deployment Controls (`NOT VERIFIED`):** External SMTP TLS relay delivery, HTTPS reverse-proxy `Strict-Transport-Security`, and multi-container WAF hardening await cloud deployment provisioning.

---

## 6. Database Privilege Separation & Permanent Backup Policy

- **Least-Privilege PostgreSQL Roles (`Phase 5B.2R`):**
  - `equitylens_migrator` (`NOSUPERUSER`, owns `stock_analyst`, `public` schema, tables, and sequences; used exclusively during controlled maintenance/Alembic upgrades).
  - `equitylens_app` (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, no schema/table ownership, zero `CREATE`/`DROP`/`ALTER`/`TRUNCATE` or `alembic_version` write privileges; granted `CONNECT` + `USAGE` + application DML + sequence `USAGE/SELECT`; configured in runtime `backend/.env`).
  - `equitylens_test` (`NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`; `REVOKE ALL ON DATABASE stock_analyst FROM PUBLIC, equitylens_test`; isolated exclusively to pre-created `stock_analyst_test` and `stock_analyst_w3_mig_test` via separate restricted `EQUITYLENS_TEST_DATABASE_URL` credentials).
- **Fail-Closed Test & QA Isolation (`backend/tests/db_isolation.py`):**
  - Requires explicit `EQUITYLENS_TEST_DATABASE_URL` before importing application modules (`backend.app.db.session`, `backend.app.main`), never falling back to operational `DATABASE_URL` or `postgres` superuser credentials.
  - Same-connection verification immediately prior to destructive test SQL checks `TESTING` env & settings, host/port, `engine.url`, `SELECT current_database()`, `current_user`, and `pg_roles.rolsuper`, failing closed with explicit `RuntimeError`s.
- **Incident Escalation & Stop Conditions:**
  - Any schema mismatch, unexpected active database session, backup checksum discrepancy, or isolation check failure triggers an immediate **STOP**, preserves logs and damaged-state snapshots without overwriting backups, and requires explicit owner approval before corrective DDL/restoration.
