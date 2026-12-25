# Milestone 1 walkthrough — how the backend actually works

> Historical milestone notes. Use the [current setup](../README.md) and [live feed guide](providers.md) to run this version.

Presentation prep. Everything below is implemented and verified in this repository.
Milestone 1 stops before any agent or LangGraph code: this is the foundation the
agents will sit on.

---

## 1. The one-paragraph pitch

A signed-in user searches a registry of 50 US and Indian listings. Selecting one
requests 1, 2 or 5 years of daily OHLCV from a `PriceProvider`. The provider returns
a pandas frame plus metadata. The backend checks that the provider's currency and
timezone agree with the instrument registry, runs nine validation/cleaning checks,
writes the cleaned bars and a persisted data-quality report in one transaction, and
returns the stored series. The React dashboard charts exactly those stored bars and
shows the quality report beside the chart.

The point of Milestone 1 is not the chart. It is the **trust boundary**: no price
reaches the database or the UI without a recorded explanation of what was checked,
what was dropped, and what was quarantined.

---

## 2. Where Milestone 1 ends

Implemented:

| Area | What exists |
| --- | --- |
| Backend scaffold | FastAPI app factory, `/api/health`, OpenAPI at `/docs`, uniform error envelope, request-id logging, CORS allowlist |
| Database | 10 tables in one Alembic revision, SQLite default, PostgreSQL by URL |
| Auth | Register, login, refresh rotation, logout, profile read/update, password change |
| Instruments | 50 seeded listings, type-ahead search, detail endpoint |
| Prices | Auth-protected OHLCV ingest, 1Y/2Y/5Y, 12-hour cache, forced refresh |
| Validation | Nine checks, findings persisted as JSON, `ok` / `degraded` / `failed` |
| Providers | Protocol + live yfinance adapter + offline recorded adapter + fallback |
| Frontend | Auth pages, debounced search, Plotly candles/line + volume, quality panel |
| Tests | 90 offline tests, non-loopback sockets blocked |

Not implemented, and deliberately so:

- Fundamental, technical, news/sentiment and risk agents
- LangGraph supervisor and routing
- Report generation, PDF/Markdown export
- Watchlist endpoints (table exists, endpoints do not)
- Email verification / password reset
- Exchange holiday calendar

The six agent-era tables already exist, empty, so Milestone 2/3 does not need a
schema rewrite.

---

## 3. Layers and request path

```
Browser (React + Vite + Plotly)
   │  fetch(..., credentials: include), dev proxy /api -> :8000
   ▼
FastAPI app factory  app/main.py
   ├── RequestLoggingMiddleware      request id, method, path, status, duration
   ├── CORSMiddleware                allowlist from settings
   ├── exception handlers            one JSON error envelope
   └── routers
        /api/health                 DB ping
        /api/auth/*                 cookies + JWT + refresh tokens
        /api/instruments/*          search, detail, prices
             │
             ▼
        services/ingestion.py       orchestration: cache → fetch → contract → validate → persist
             ├── providers/         Protocol, registry, yfinance, recorded fixtures
             └── validation/ohlcv.py  nine rules, findings, status
             │
             ▼
        SQLAlchemy 2.x models  ──►  SQLite / PostgreSQL
```

Key idea: routers are thin. They validate input, load the instrument, and delegate.
Business logic lives in services. Data-source details live behind a Protocol. The
routers never know whether data came from Yahoo or a CSV.

### Boot sequence

`app/main.py:create_app()`:

1. Loads `Settings` (pydantic-settings, `.env`, environment variables).
2. Configures logging.
3. Lifespan startup runs `SELECT 1`. If the DB is down it logs a warning, it does
   not crash the process. Health checks report the failure instead.
4. Adds request logging and CORS middleware.
5. Registers exception handlers.
6. Mounts `/api` and the root `/health` probe.

`app/db.py` caches one engine and one sessionmaker. `get_db()` yields a session and
always closes it. SQLite gets `check_same_thread=False`; PostgreSQL uses psycopg 3.

---

## 4. The data model

`app/models.py` has 10 tables. Six come from the specification; four are additions.

Specification tables:

- `users`
- `research_tasks`
- `agent_results`
- `source_documents`
- `research_reports`
- `saved_stocks`

Added because Milestone 1 needs them:

- `instruments` — one row per **listing**, not per company. `RELIANCE` on NSE and
  BSE are different instruments with different provider symbols, currencies and
  timezones. The exchange suffix is data (`provider_symbol`), never string logic.
- `price_bars` — normalised OHLCV, unique on `(instrument_id, date)`.
- `data_quality_reports` — the persisted evidence for every ingest.
- `refresh_tokens` — server-side revocable sessions; only SHA-256 hashes stored.

Design choices worth saying out loud:

- Primary keys are all `id`; the specification's `user_id`, `task_id`, etc. are kept
  as the foreign-key names. Documented mapping in `docs/schema.md`.
- Timestamps are naive UTC. The exchange-local **trading date** is `price_bars.date`,
  so a New York bar and a Mumbai bar cannot be confused.
- Enums are `VARCHAR + CHECK` (`native_enum=False`), not PostgreSQL `CREATE TYPE`,
  so migrations behave the same on SQLite and PostgreSQL.
- Prices are `Float`; `Numeric` adds no accuracy for provider-rounded OHLCV.
- `close` is raw close. `adj_close` is stored alongside, `is_adjusted=false`.
  Milestone 2 indicators can switch to adjusted prices without re-ingesting.
- Deleting a user cascades to their tokens, tasks and saved stocks. Deleting an
  instrument cascades to its bars and quality reports. `research_tasks.instrument_id`
  is nullable and does not cascade, so research history survives a delisting.

---

## 5. Authentication, exactly as implemented

Files: `app/security.py`, `app/services/auth_service.py`, `app/routers/auth.py`,
`app/deps.py`.

### Passwords

- Argon2id through `pwdlib.PasswordHash.recommended()`.
- Minimum 10 characters, maximum 128 (`app/schemas/auth.py`).
- Emails are trimmed and lower-cased before storage and lookup.
- Unknown email still runs a dummy Argon2 verify, so login timing does not reveal
  which accounts exist.

### Access token

- JWT, HS256, 15-minute TTL.
- Payload: `sub` (user id as string), `type=access`, `iat`, `exp`, random `jti`.
- Delivered in an **httpOnly** cookie named `access_token`, scoped to path `/api`.
- `get_current_user` accepts either the cookie or an `Authorization: Bearer` header,
  decodes the JWT, rejects wrong `type`, loads the user, rejects missing/inactive
  users with 401.
- Stateless: logout does not invalidate an already-issued access token; it expires
  within 15 minutes. Refresh tokens are the revocable part.

### Refresh token

- Opaque `secrets.token_urlsafe(48)`, never stored raw.
- Database stores only `sha256(raw)` in `refresh_tokens.token_hash`.
- TTL 7 days, httpOnly cookie scoped to `/api/auth`.
- **Rotation on every refresh**: the old row gets `revoked_at`, a new one is issued.
- **Reuse detection**: presenting an already-revoked refresh token revokes *every*
  active refresh token for that user. The assumption is theft.
- Logout revokes the current refresh token and clears both cookies.
- Password change revokes all refresh tokens and clears cookies.

### Login rate limit

`app/services/rate_limit.py`:

- Key is `normalised_email|client_ip`.
- Five failures in a 15-minute sliding window triggers 429 with `Retry-After`.
- Successful login clears the counter.
- In-memory dict guarded by a lock. Correct for one process; Redis is the scale-out
  answer and is explicitly deferred.

### Endpoints

| Method | Path | Auth | Result |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | no | 201 user, starts session |
| POST | `/api/auth/login` | no | 200 user, starts session |
| POST | `/api/auth/refresh` | refresh cookie | 204, rotates both cookies |
| POST | `/api/auth/logout` | refresh cookie | 204, revokes and clears |
| GET | `/api/auth/me` | access | current user |
| PATCH | `/api/auth/me` | access | update name / market / default period |
| POST | `/api/auth/password/change` | access | 204, ends all sessions |

Frontend behavior (`frontend/src/lib/api.ts`): any 401 on a normal API call triggers
one silent `POST /api/auth/refresh`, then retries the original request once. The
refresh call is single-flight, so ten parallel 401s produce one refresh. The auth
context also refreshes proactively every 12 minutes, before the 15-minute access
token expires.

---

## 6. Instrument registry and search

Seed source: `backend/app/data/universe.csv` (50 rows: 25 US, 25 India).

`python -m app.cli seed` (`app/cli.py`):

- For each CSV row, derives market, currency, timezone and provider symbol from the
  exchange:
  - NSE -> `IN`, INR, `Asia/Kolkata`, `SYMBOL.NS`
  - BSE -> `IN`, INR, `Asia/Kolkata`, `SYMBOL.BO`
  - NYSE/NASDAQ -> `US`, USD, `America/New_York`, `SYMBOL`
- Upserts by `(symbol, exchange)`. Re-running is safe and reports
  `inserted / updated / unchanged`.

`GET /api/instruments/search?q=rel&market=IN&limit=10`:

- `ILIKE '%term%'` against symbol and name.
- Prefix matches on the symbol rank first (`CASE WHEN symbol ILIKE 'term%' THEN 0 ELSE 1`).
- Optional market filter, limit 1–25, total count returned.
- Public endpoint: search does not require a login; prices do.

`GET /api/instruments/{id}` returns detail including timezone, sector,
provider symbol and active flag.

---

## 7. The heart: price ingestion

`app/services/ingestion.py:get_price_series()`. This is the flow to know cold.

```
GET /api/instruments/{id}/prices?period=1Y&refresh=false
  │
  ├─ auth: get_current_user
  ├─ load Instrument or 404
  │
  ├─ latest report for (instrument, period) exists and is fresh?
  │     rows_stored > 0 and created_at < 12 hours old
  │     └─ YES: read bars by report window, return cached=true, no provider call
  │
  ├─ NO: select provider from settings
  │     recorded → fixtures only
  │     live     → yfinance, with fixtures as fallback
  │
  ├─ provider.fetch_daily(ref, period) -> (pandas frame, ProviderMeta)
  │
  ├─ assert_provider_contract(ref, meta)
  │     provider currency must equal registry currency
  │     provider timezone must equal registry timezone
  │     mismatch -> write failed report, 502 provider_contract_violation, store nothing
  │
  ├─ validate_and_clean(frame, period, stale_check, meta)
  │     returns (clean frame, DataQualityReport)
  │
  ├─ report.status == failed (zero usable rows)?
  │     └─ YES: write failed report, 502 no_usable_data
  │
  ├─ _persist(...) in one transaction:
  │     DELETE price_bars for this instrument inside [window_start, window_end]
  │     INSERT every cleaned bar
  │     INSERT one data_quality_reports row
  │     COMMIT
  │
  └─ read bars back from the DB by the stored report window
        return PriceSeriesOut(bars, quality, cached=false)
```

Why read back from the DB instead of returning the frame? The API then returns
exactly what was persisted, not a parallel in-memory version. What you see is what
was stored.

### Upsert strategy

Delete-then-insert inside one transaction, scoped to the requested window. This is
dialect-independent (no `ON CONFLICT` differences between SQLite and PostgreSQL) and
idempotent: ingesting the same window twice leaves the same bar count. Tests assert
both properties.

### Caching

- Cache key is `(instrument, period)`, not the whole instrument.
- Fresh means: a quality report exists, `rows_stored > 0`, and it is younger than
  `PRICE_CACHE_TTL_HOURS` (12).
- `refresh=true` bypasses the cache.
- Switching 1Y -> 2Y -> 5Y is three separate ingests, because each window is a
  different report.
- Cached responses still include the full quality report and `cached: true`.

### Failure mapping

| Condition | HTTP | Error code | DB effect |
| --- | --- | --- | --- |
| Provider has no rows for symbol | 502 | `unknown_symbol` | none |
| Currency/timezone contradicts registry | 502 | `provider_contract_violation` | failed quality report |
| Provider unreachable | 503 | `provider_unavailable` | none |
| Validation leaves zero usable rows | 502 | `no_usable_data` | failed quality report |
| Instrument id not found | 404 | `instrument_not_found` | none |
| Not signed in / bad access token | 401 | `not_authenticated` | none |

---

## 8. The nine validation rules

`app/validation/ohlcv.py:validate_and_clean()`. Order is fixed so results reproduce.

| # | Rule | What happens | Severity |
| --- | --- | --- | --- |
| 1 | Empty window | No rows at all -> status failed | error |
| 2 | Duplicate dates | Sort by date, keep the last row per date | info |
| 3 | Null OHLC/volume | Coerce numeric, drop rows with any missing required value; >1% of the window is a warning, otherwise info | info / warning |
| 4 | Impossible OHLC | `high < low`, `close > high`, `close < low`, or any OHLC <= 0 -> quarantine (drop) | error |
| 5 | Negative volume | Clamp to 0 | warning |
| 6 | Calendar gap | Compare against weekdays; a run of more than 5 consecutive missing weekdays is flagged | warning |
| 7 | Stale data | Latest bar older than 2 weekdays vs today | warning |
| 8 | 52-week cross-check | If >=200 bars and data is recent, compare the last 252 bars' high/low against provider-reported 52-week high/low; >2% info, >5% warning | info / warning |
| 9 | Status + window | Rows left = 0 -> failed; any warning/error finding -> degraded; otherwise ok. Set `window_start` / `window_end` | — |

Important subtleties:

- **`degraded` does not mean the data was rejected.** It means usable rows remain but
  at least one warning/error was recorded. An invalid row can be quarantined while
  the rest of the window still charts as `degraded`.
- **`failed` is reserved for zero usable rows** (empty window, or every row dropped).
- Findings keep at most the first five dates in the API payload, so the JSON stays
  small. Counts still reflect the full set.
- Calendar gaps use weekdays only. There is no exchange holiday calendar yet, so a
  market holiday can appear as a gap. This is declared in `docs/scope.md`, and the
  system degrades rather than hiding the data.
- The 52-week cross-check only runs when the data is recent (last bar within 7 days)
  and there are at least 200 bars, because comparing an old window to today's 52-week
  range would be meaningless.
- The validator never interpolates or forward-fills missing prices. Missing rows are
  reported, never invented.

Each ingest writes one `data_quality_reports` row with:

- `period`, `provider`, `status`
- `rows_fetched`, `rows_stored`, `rows_dropped`, `rows_quarantined`,
  `duplicates_removed`
- `window_start`, `window_end`
- `findings` as JSON: code, severity, count, message, dates
- `created_at`

This is the evidence trail. The UI reads the same row the API returns.

---

## 9. Provider abstraction

`app/providers/base.py` defines the contracts:

```python
class PriceProvider(Protocol):
    name: str
    def fetch_daily(self, ref: InstrumentRef, period: Period) -> tuple[pd.DataFrame, ProviderMeta]: ...
```

`FundamentalsProvider` and `NewsProvider` are empty Protocols marking the Milestone 2
seams. No agent code exists yet.

Three implementations:

1. **`RecordedProvider`** (`recorded_provider.py`) — replays committed CSVs in
   `app/data/fixtures/`. Slices by `last_date - 365/730/1826 days`, so 1Y < 2Y < 5Y.
   Reads currency, timezone and 52-week range from `_meta.json`. Raises
   `ProviderUnavailableError` if the fixture is missing.
2. **`YFinanceProvider`** (`yfinance_provider.py`) — `yf.Ticker(symbol).history(...)`
   with `auto_adjust=False`, `interval=1d`. Converts the tz-aware index from UTC to
   the instrument's exchange timezone before taking the date. Metadata via
   `fast_info` is best effort; if it fails, prices are still returned with `None`
   metadata and the contract check simply skips those fields.
3. **`FallbackProvider`** (`registry.py`) — calls live first. **Only**
   `ProviderUnavailableError` triggers the fixture fallback. Unknown symbols and
   contract violations are real answers and are never masked. If the fallback runs,
   it fills missing currency/timezone from the registry so the contract check still
   has a consistent baseline.

`get_price_provider()` selects from settings:

- `PROVIDER_MODE=recorded` (default) -> recorded only
- `PROVIDER_MODE=live` + fallback enabled -> fallback wrapper
- `PROVIDER_MODE=live` + fallback disabled -> yfinance only

Fixtures are recorded with:

```bash
python -m app.cli record RELIANCE --exchange NSE --period 5Y
```

That command writes the CSV and updates `_meta.json` with currency, exchange,
timezone, 52-week high/low, capture timestamp and period. Four fixtures are
committed: AAPL, MSFT, RELIANCE.NS, TCS.NS (about 1,236 rows each).

---

## 10. Errors, logging, config

### Uniform error envelope

Every non-2xx response (`app/errors.py`) is:

```json
{
  "error": {
    "code": "provider_unavailable",
    "message": "Market data provider is currently unavailable.",
    "details": null,
    "request_id": "..."
  }
}
```

`AppError` covers expected failures. `RequestValidationError` becomes 422 with
per-field details. Starlette HTTP errors are wrapped. The catch-all handler logs the
traceback and returns a generic 500, so internals never leak.

### Request logging

`RequestLoggingMiddleware` accepts or generates `X-Request-ID`, stores it on
`request.state`, logs method, path, status and duration, and echoes it in the
response header. The same id appears in error bodies, so a UI error can be traced to
one log line. Logs never include cookies, tokens or headers.

### Config

`app/config.py` is a pydantic-settings class read from environment / `backend/.env`:

- `DATABASE_URL` (SQLite default, PostgreSQL by URL)
- `JWT_SECRET` (min 32 chars; refuses the dev default in production)
- access/refresh TTLs, cookie flags
- CORS origins
- provider mode, fallback flag, cache TTL, stale check
- login rate-limit knobs
- fixture directory and universe path

`get_settings()` is `lru_cache`d, so tests clear the cache when they change env vars.

---

## 11. Frontend contract

The frontend is not the focus of a backend explanation, but three details matter:

1. **Same-origin in development.** Vite proxies `/api` to `127.0.0.1:8000`, so the
   httpOnly cookies are first-party. No token is ever read by JavaScript.
2. **Silent refresh.** A 401 triggers one refresh and one retry. The refresh endpoint
   is excluded from the retry list to avoid loops.
3. **The chart is fed by the API response, not a separate quote call.** The
   `Research` page fetches instrument detail, then the price series, then renders
   Plotly candles/line plus volume, the quality panel and the source/period footer.

The quality panel is the visible proof of the backend contract: provider, rows kept
vs fetched, dropped, quarantined, duplicates removed, timestamp, and each finding's
message and dates.

---

## 12. Tests and measured evidence

Run from `backend/`:

```bash
uv run pytest -q        # 90 passed
uv run ruff check .
```

The test harness (`tests/conftest.py`):

- forces `PROVIDER_MODE=recorded`
- disables stale checks so fixture age cannot fail tests
- creates a temp SQLite DB and runs the real Alembic migration
- truncates every table between tests
- monkeypatches `socket.connect` / `connect_ex` to raise on any non-loopback host

That last point is the strong claim: the suite passing proves the app works with the
network switched off. Provider tests monkeypatch `yfinance.Ticker`, so the live
adapter's column mapping, timezone conversion and error classes are still tested.

Measured on the development machine (2026-11-11):

| Metric | Value |
| --- | --- |
| Tests | 90 passing, 0 network calls |
| Instruments | 50 (25 US, 25 India) |
| Fixture rows | 1,236 RELIANCE/TCS; 1,255 AAPL/MSFT |
| Live cold request, AAPL 2Y | 1.12 s |
| Recorded cold request, RELIANCE 2Y | 34 ms |
| Warm cached request | 4–5 ms |

Current local sanity check (recorded mode):

```
RELIANCE (NSE) period=1Y
  status          : ok
  rows fetched    : 248
  rows stored     : 248
  rows dropped    : 0
  rows quarantine : 0
  window          : 2025-11-11 -> 2026-11-11
```

---

## 13. How Milestone 2 plugs in

No rewrite needed:

- `research_tasks` already has `ticker`, `market`, `requested_period`, `status`,
  `error_message`, timestamps.
- `agent_results` already has `agent_name`, `status`, `output_json`, `error_message`.
- `source_documents` already has `source_type`, title, URL, published/retrieved
  timestamps and `content_hash`, which is what citation coverage needs.
- `research_reports` already has one-report-per-task uniqueness and a limitations
  column.
- `FundamentalsProvider` and `NewsProvider` Protocols are declared.
- `price_bars.adj_close` is stored for indicators.
- `require_owned_task_or_404()` already enforces ownership in the query, returning
  404 for another user's task so ids stay unenumerable.

The intended Milestone 2 work is to implement the ratio and indicator functions, add
the fundamental/technical/news/risk agents behind structured outputs, then Milestone 3
adds the LangGraph supervisor and report generation.

---

## 14. Demo script (offline-safe, about 7 minutes)

### Before the demo

```bash
cd stock-research-analyst
make db          # alembic upgrade head
make seed        # 50 instruments, idempotent
make test        # 90 tests, no network
```

Keep `PROVIDER_MODE=recorded`. It cannot fail because of Yahoo, rate limits or Wi-Fi.

### Terminal beats

```bash
cd backend

# 1. Prove the schema is current
uv run alembic check

# 2. Prove the registry
uv run python -m app.cli seed
# -> 0 inserted, 0 updated, 50 unchanged

# 3. Prove validation + quality report
uv run python -m app.cli validate RELIANCE --exchange NSE --period 1Y
# -> status ok, 248 fetched, 248 stored, window printed

# 4. Show the machine-readable evidence
uv run python -m app.cli validate AAPL --exchange NASDAQ --period 1Y --json
```

Then `make dev`, open <http://localhost:5173>:

1. Register a new account. Point out the httpOnly cookies in DevTools; there is no
   token in local storage.
2. Search `REL` or `RELIANCE`. Show the debounced type-ahead across both markets.
3. Open RELIANCE. Show candles, volume, the 1Y/2Y/5Y switch, and the quality panel.
4. Click "Fetch again with a fresh pull". Point out `cached` changing from true to
   false, and the new quality report timestamp.
5. Open a second instrument (AAPL) to show the second market and currency.
6. Show `/docs` and `/api/health`.

### If asked to prove it is not hard-coded

- Open `app/data/fixtures/RELIANCE.NS.csv` and show raw rows.
- Open `app/services/ingestion.py` and walk the numbered pipeline.
- Show `data_quality_reports` contents with `sqlite3` or a short query.
- Switch `PROVIDER_MODE=live` only if the network is reliable; otherwise explain the
  recorded/live adapter swap and the fallback rule.

---

## 15. Likely questions and honest answers

**"Is this the whole project?"**
No. This is Milestone 1: identity, registry, validated historical data, schema and
dashboard. The four agents, LangGraph supervisor and report generation are Milestones
2–3. The tables and provider Protocols for them already exist.

**"Why SQLite and not PostgreSQL?"**
SQLite is the zero-setup default. SQLAlchemy 2.x and Alembic target both; the schema
avoids SQLite-specific SQL and uses batch mode only for SQLite ALTERs. PostgreSQL is
supported by `DATABASE_URL` and a compose file is authored, but Docker was not
available on the development machine, so only SQLite is claimed as verified end to
end. That limitation is stated rather than hidden.

**"How do you know the prices are correct?"**
We do not claim exchange-grade correctness. We claim **validated internal
consistency plus metadata cross-checks**: currency/timezone contract, duplicate
dates, null and impossible OHLC, negative volume, calendar gaps, staleness and a
52-week high/low cross-check. Every result is persisted with counts and findings.
The raw provider data and retrieval timestamp are stored on every bar.

**"What happens if Yahoo is down during the demo?"**
In `recorded` mode there is no live call. In `live` mode, only a transport
unavailability falls back to fixtures; an unknown symbol or metadata contradiction
is surfaced as a real error. If fallback is disabled, the API returns 503
`provider_unavailable`.

**"What if the provider reports the wrong currency?"**
The ingest aborts before writing any price bars. A failed quality report is written,
and the API returns 502 `provider_contract_violation`. Contradictory data is never
stored.

**"Why delete and re-insert instead of upsert?"**
It is idempotent and dialect-independent. There is no `ON CONFLICT` divergence
between SQLite and PostgreSQL. The delete and insert share one transaction, so a
failure cannot leave a half-written window.

**"Why is an invalid row `error` severity but the status only `degraded`?"**
Severity describes the finding; status describes the surviving dataset. If bad rows
are quarantined but usable rows remain, the series is `degraded`. `failed` means
nothing usable remains.

**"Is logout immediate?"**
The refresh token is revoked server-side immediately, so no new access token can be
minted. The current access JWT remains valid until it expires, at most 15 minutes,
because it is stateless. This is a stated tradeoff; a denylist or shorter TTL is the
upgrade path.

**"What about CSRF?"**
Cookies are httpOnly and `SameSite=Lax`, the API is JSON-only, and CORS is an
explicit allowlist. There is no separate CSRF token. That is adequate for the
coursework deployment but worth naming as a hardening item.

**"Does it handle market holidays?"**
Not yet. Gap detection compares weekdays, so a holiday can be flagged. It degrades
the status and reports the dates; it never fabricates or interpolates bars. An
exchange holiday calendar is a Milestone 2 refinement.

**"Why only four offline fixtures for 50 instruments?"**
Fixtures are for deterministic tests and demos. Any other symbol works in `live`
mode or after `python -m app.cli record`. This is documented.

**"How does this scale to agents?"**
The agent-era tables already exist. `agent_results.output_json` takes structured
outputs. `source_documents.content_hash` supports deduplication and citation
coverage. The supervisor will write into `research_tasks` / `agent_results` and the
report into `research_reports`, without touching the price pipeline.

**"What would you do next?"**
Milestone 2: ratio and indicator functions with numerical tests, fundamental and
technical agents with structured outputs, RSS/EDGAR ingestion with source metadata,
then risk and supervisor orchestration in Milestone 3.

---

## 16. Numbers to have ready

- 50 instruments: 25 US (NASDAQ/NYSE), 25 India (NSE/BSE)
- 10 database tables, 6 from the spec + 4 additions
- 1 Alembic revision
- 9 validation checks
- 7 auth endpoints
- 3 provider implementations (recorded, yfinance, fallback wrapper)
- 90 tests, 0 network calls
- 12-hour price cache
- 15-minute access token, 7-day refresh token
- 1Y ≈ 248 sessions; fixture history ≈ 1,236–1,255 rows

---

## 17. Known rough edges (do not oversell)

These are real and worth knowing if someone probes the code:

- `_failed_report()` always writes the finding code `provider_contract_violation`,
  even when the failure is `no_usable_data`. The HTTP error code is correct; the
  stored finding label is imprecise.
- Cached responses report the *current* `provider_mode`, not the mode used when the
  data was ingested.
- Quality reports accumulate on every refresh; there is no retention policy.
- The 52-week cross-check can produce false mismatches for instruments with corporate
  actions, because the stored close is raw and the provider range may be adjusted.
- Search is `ILIKE` with no full-text index. Fine at 50 rows, not a general search
  design.
- The rate limiter is per process, not shared.
- The frontend's `AuthContext` silently refreshes every 12 minutes even if the tab is
  idle; harmless, but it is polling.
