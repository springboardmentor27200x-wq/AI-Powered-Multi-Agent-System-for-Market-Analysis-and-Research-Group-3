# Database schema — Milestone 1

> Historical milestone notes. Use the [current setup](../README.md) and [live feed guide](providers.md) to run this version.

SQLite is the default (zero-setup) engine; PostgreSQL is supported by changing
`DATABASE_URL`. Both are exercised through SQLAlchemy 2.x with Alembic migrations
(`render_as_batch` for SQLite ALTERs, `compare_type` on).

## Entity relationship diagram

Rendered diagram for slides and the report: [`erd.svg`](erd.svg). Regenerate it with
`python3 docs/generate_erd.py` after changing `backend/app/models.py`.

```mermaid
erDiagram
    users ||--o{ refresh_tokens : "has sessions"
    users ||--o{ research_tasks : "requests"
    users ||--o{ saved_stocks : "saves"
    instruments ||--o{ price_bars : "has"
    instruments ||--o{ data_quality_reports : "validated by"
    instruments ||--o{ saved_stocks : "saved as"
    instruments ||--o{ research_tasks : "researched in"
    research_tasks ||--o{ agent_results : "produces"
    research_tasks ||--o{ source_documents : "cites"
    research_tasks ||--o{ research_reports : "summarised by"

    users {
        int id PK
        string email UK
        string password_hash
        string full_name
        enum market_pref "US|IN"
        enum default_period "1Y|2Y|5Y"
        bool is_active
        datetime created_at
        datetime updated_at
    }
    refresh_tokens {
        int id PK
        int user_id FK
        string token_hash UK "sha256 hex"
        datetime expires_at
        datetime revoked_at "null = active"
        string user_agent
        string ip
        datetime created_at
    }
    instruments {
        int id PK
        string symbol
        string name
        enum exchange "NSE|BSE|NYSE|NASDAQ"
        enum market "US|IN"
        string currency
        string timezone
        string provider_symbol UK
        string sector
        bool is_active
        datetime created_at
    }
    price_bars {
        int id PK
        int instrument_id FK
        date date
        float open
        float high
        float low
        float close
        float adj_close
        bigint volume
        bool is_adjusted
        string source
        datetime retrieved_at
    }
    data_quality_reports {
        int id PK
        int instrument_id FK
        enum period
        string provider
        enum status "ok|degraded|failed"
        int rows_fetched
        int rows_stored
        int rows_dropped
        int rows_quarantined
        int duplicates_removed
        date window_start
        date window_end
        json findings
        datetime created_at
    }
    research_tasks {
        int id PK
        int user_id FK
        int instrument_id FK
        string ticker
        enum market
        enum requested_period
        enum status "pending|running|completed|failed"
        text error_message
        int recovery_attempts
        datetime created_at
        datetime completed_at
    }
    agent_results {
        int id PK
        int task_id FK
        string agent_name
        enum status
        json output_json
        text error_message
        datetime created_at
    }
    source_documents {
        int id PK
        int task_id FK
        enum source_type "news|filing|market_data|web"
        string title
        string source_url
        datetime published_at
        datetime retrieved_at
        string content_hash
    }
    research_reports {
        int id PK
        int task_id FK_UK
        text report_content
        text summary
        text limitations
        datetime created_at
    }
    saved_stocks {
        int id PK
        int user_id FK
        int instrument_id FK
        datetime created_at
    }
```

## Mapping to the specification's table names

The specification lists columns such as `user_id`, `task_id`, `result_id`,
`source_id`, `report_id` and `saved_stock_id`. Each of those is the primary key of
its table, so the implementation names every primary key `id` and keeps the
specification's name on the foreign key that references it:

| Specification | Implementation |
| --- | --- |
| `users.user_id` | `users.id` |
| `research_tasks.task_id` | `research_tasks.id` |
| `agent_results.result_id` | `agent_results.id` |
| `source_documents.source_id` | `source_documents.id` |
| `research_reports.report_id` | `research_reports.id` |
| `saved_stocks.saved_stock_id` | `saved_stocks.id` |

## Additions beyond the specification (and why)

| Table | Reason |
| --- | --- |
| `instruments` | One row per *listing*, not per company. `RELIANCE` on NSE and BSE are distinct instruments with distinct provider symbols (`.NS` / `.BO`), currencies and timezones. Without this table the market suffix leaks into every query. |
| `price_bars` | Normalised OHLCV, unique on `(instrument_id, date)`. Validation and later indicator work need a queryable series, not a JSON blob. |
| `data_quality_reports` | Persisted evidence for "data validation checks implemented": every ingest writes one row with counts and findings. |
| `refresh_tokens` | Server-side revocable sessions. Only SHA-256 hashes are stored, so a database leak cannot be replayed. |

## Design decisions

- **Timestamps are naive UTC.** Convenience on SQLite, predictable on PostgreSQL.
  The exchange-local *trading date* lives in `price_bars.date`, so a New York bar
  and a Mumbai bar cannot be confused.
- **Enums are VARCHAR + CHECK** (`native_enum=False`). PostgreSQL `CREATE TYPE`
  makes migrations painful; a check constraint behaves identically on both engines.
- **Prices are `Float`.** `Numeric` on SQLite emits conversion warnings and adds no
  accuracy for OHLCV values that are already provider-rounded.
- **`close` is the provider's raw close; `adj_close` holds the adjusted series and
  `is_adjusted=false` is recorded.** Both series survive, so Milestone 2's
  indicators can switch to adjusted prices without re-ingesting.
- **Upsert strategy: delete-then-insert inside one transaction** for the requested
  window. Dialect-independent (no `ON CONFLICT` divergence) and idempotent: running
  the same ingest twice leaves the same row count.
- **Rationale for `saved_stocks.instrument_id` instead of the specification's
  `ticker`.** A ticker string can drift (renames, exchange moves); a foreign key
  cannot.
- **Ownership is always enforced in the query**, never by comparing after loading:
  `require_owned_task_or_404` filters on `user_id` and returns 404 for another
  user's task so ids stay unenumerable.

## Constraint inventory

| Table | Constraint |
| --- | --- |
| `users` | unique index on `email` (stored lower-cased) |
| `refresh_tokens` | unique `token_hash`; index on `user_id` |
| `instruments` | unique `(symbol, exchange)`; unique `provider_symbol`; indexes on `market`, `symbol`, `name` |
| `price_bars` | unique `(instrument_id, date)`; index on `instrument_id` |
| `data_quality_reports` | index `(instrument_id, created_at)` |
| `research_tasks` | index `(user_id, created_at)` |
| `research_reports` | unique `task_id` (one report per task) |
| `saved_stocks` | unique `(user_id, instrument_id)` |
| all foreign keys | `ON DELETE CASCADE` except `research_tasks.instrument_id` (nullable, no cascade) |
