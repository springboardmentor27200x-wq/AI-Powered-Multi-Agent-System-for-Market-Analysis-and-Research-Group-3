# Milestone 1 Scope and Design

## Scope

The initial product is an educational stock-research dashboard. Its primary market is Indian equities listed on BSE and NSE. Users may enter other Yahoo Finance ticker symbols, but coverage and history are not guaranteed. The current curated selector contains BSE-style `.BO` tickers; when Yahoo Finance returns fewer than two daily observations for a BSE ticker, the backend tries the matching NSE `.NS` ticker and reports which symbol supplied the chart data.

The initial analysis is daily closing prices. The dashboard supports history since a selected year from 2010 onward, a rolling number of years, the current year, a calendar year, or a specific month and year. Available history depends on the security's listing date and provider coverage.

LangGraph and AI-agent execution are outside Milestone 1. The schema includes agent-result and report records so later milestones have a place to persist their outputs.

## Data Providers

### Prices

The current prototype uses `yfinance` to retrieve Yahoo Finance daily history. For BSE `.BO` symbols, if the returned history is materially shorter than the requested period, the backend compares it with the corresponding NSE `.NS` listing and uses the listing with more validated observations. The library is not affiliated with or endorsed by Yahoo, and its maintainers direct users to Yahoo's terms for rights to downloaded data. Treat this as a local educational prototype; do not redistribute or deploy the data without confirming that the applicable terms permit the intended use. Yahoo data may be delayed, incomplete, throttled, or changed without notice.

### Financial news

The initial prototype used [Marketaux](https://www.marketaux.com/documentation) for company-filtered news. The current application integration uses NewsData.io (see Milestone 2) for article links, publication dates, snippets, and optional provider sentiment. Its API token is read from `backend/.env`; without it, news is reported as unavailable while price research continues to work. Coverage for each BSE/NSE symbol must be checked at runtime; global coverage does not guarantee every company has articles.

The dashboard displays the headline, short provider snippet, source, publication time, optional entity sentiment, and link to the original publisher; it does not fetch or reproduce full article text. News is cached in backend memory. Review provider and publisher terms before public release; this document is not a license grant. Keep any API token server-side in `backend/.env`.

[NewsAPI's Developer plan](https://newsapi.org/pricing) currently lists 100 requests per day and a 24-hour article delay, and its terms limit that plan to development and testing, not staging or production. It is not the selected provider for a deployed dashboard.

## SQLite Schema

The SQLAlchemy models create the following tables at backend startup:

| Table | Purpose and key relationships |
|---|---|
| `users` | Login identity and password hash. A user owns research tasks and saved stocks. |
| `research_tasks` | Requested symbol, exchange/currency hints, selected date range, status, timestamps, and error state; belongs to a user. |
| `agent_results` | One result per task, agent, and attempt; stores status, JSON output, timestamps, and errors. |
| `source_documents` | News/source metadata attached to a task: provider, external ID, title, URL, snippet, source name, publication time, and metadata JSON. |
| `research_reports` | One report per task, with title, summary, and structured report JSON. |
| `saved_stocks` | User watchlist entries, unique per user and symbol. |

Deleting a user cascades to that user's tasks and saved stocks. Deleting a task cascades to its agent results, source documents, and report. SQLite foreign-key enforcement is enabled.

The current startup uses SQLAlchemy `create_all`, which creates missing tables but does not migrate changed columns. Use Alembic migrations before evolving or deploying the schema. CRUD workflows for tasks, news documents, reports, and saved stocks are not implemented yet; their tables are the Milestone 1 schema foundation.

## Current Implementation Status

- Implemented: React dashboard, login/registration, protected FastAPI endpoints, SQLite users, symbol search, yfinance daily history, selectable date ranges, and BSE-to-NSE fallback disclosure.
- Implemented: the six-table SQLAlchemy schema and relationships.
- Implemented: company-news lookup and dashboard panel with NewsData.io, source links, a short metadata/snippet display, and independent error/loading states.
- Planned, not implemented: persistence of fetched news into `source_documents`, saved-stock CRUD, research-task/report endpoints, and agent execution. Milestone 2 now includes deterministic individual analysis agents; LangGraph supervision and persistence remain later work.
- Data validation rejects invalid symbols and unusable histories, removes dates with duplicate observations, filters rows with missing or nonnumeric available OHLCV values, checks finite values, positive prices, nonnegative volume, and OHLC consistency. The API reports valid/rejected row counts, duplicate dates, and missing OHLCV fields; provider omissions are marked as partial validation. The chart still displays closing prices only. Automated live-provider contract tests remain future work.
