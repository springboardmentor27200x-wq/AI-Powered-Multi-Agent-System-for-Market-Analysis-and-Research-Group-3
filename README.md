# Stock Research Analyst

Search US and Indian equities, inspect daily price history, compare fundamentals,
review dated headlines and measure historical risk. Each account has its own
watchlist and saved reports. Follow the numbered evidence links to check a
calculation or source, then download the report as Markdown or print to PDF.

[Market data](docs/providers.md) · [Deployment](docs/deployment.md) · [Concurrency and limits](docs/multiuser.md) · [Load testing](docs/load-testing.md) · [Offline evaluation](docs/evaluation.md)

## Run locally

Use Python 3.12, uv and Node 24 with npm. For the local PostgreSQL launcher,
install PostgreSQL 17 command-line tools and OpenSSL on macOS or Linux.

```sh
make setup
make live-postgres
```

Open [the dashboard](http://127.0.0.1:5173) and create an account. The launcher
creates a socket-only database under `.postgres-live/`, applies migrations,
syncs the listings, builds the dashboard and starts FastAPI on port 8000.
Stop with Ctrl+C or `make stop-local`. Data survives a restart. Sign in again
after restarting because the local launcher generates a new signing key.

For development with hot reload and SQLite, run these commands after setup
instead of the PostgreSQL launcher. Both workflows use the same ports.

```sh
make db
make seed
make dev
```

Use [the development dashboard](http://localhost:5173) and [interactive API docs](http://localhost:8000/docs).
For configuration see [backend/.env.example](backend/.env.example). Remove
legacy recorded provider and fallback settings when upgrading an old checkout.
Back up existing data before applying migrations.

## Try a research workflow

1. Search by company, exchange ticker or provider symbol. Try `SHOP`,
   `BRK.B`, `SUZLON.NS` or `TCS.BO`. Confirm the exchange and currency.
   Set a preferred market and default time window under **Preferences**.
2. Open the listing and save it to your watchlist. Compare one, two and five
   years of daily prices. Check the last trading date, retrieval timestamp and
   quality findings. Data can be delayed. The app does not stream trades.
3. Choose **Run research**. Check each section's sources, time period and
   limitations. Financial statements, adjusted prices and news coverage vary
   by listing. Missing data is identified in the affected section.
4. Choose **Save report**. Ask a focused question or leave it blank to run all
   four analyses. Reopen the dated snapshot from **Saved reports**.
   Saved reports retain the original evidence even after prices change.

The default summary uses rules applied to the evidence. Setting `GEMINI_API_KEY`
enables model calls, which may incur charges. Check data sharing rights before
enabling them. Reports are research aids and do not predict future returns.

## Coverage and deployment

Runtime data is live only. The directory sync covers supported equity listings
on Nasdaq, NYSE, NSE and BSE. Search ranks exact matches first and returns up
to 25 suggestions per query. Enter a more specific name or symbol to narrow
the results. The catalog has no fixed ticker count. Run `make seed` to refresh
it against the configured database. The PostgreSQL launcher refreshes on start.

Local testing uses yfinance and public directories by default. The
[yfinance project](https://github.com/ranaroussi/yfinance/blob/main/README.md)
describes Yahoo's API as intended for personal use. Production Compose requires
a licensed feed adapter and schedules daily directory refreshes. No vendor
subscription is bundled. See the [adapter contract](docs/providers.md) and
[production checklist](docs/deployment.md) before opening registration.

## Architecture and checks

React and Vite call FastAPI on the same origin. FastAPI validates daily bars,
stores independent price snapshots per period, and runs a durable LangGraph
workflow with PostgreSQL task locks and owner-scoped access. Submit reports
with `POST /api/research`, poll `GET /api/research/{task_id}`, then fetch
`GET /api/reports/{report_id}`. A repeated submission of the same in-progress
request returns the existing task ID.

```sh
make check
make evaluate
cd frontend && npx playwright install chromium && cd ..
make e2e
```

The checks use isolated test inputs. Installed Chrome also works with
`PLAYWRIGHT_CHANNEL=chrome make e2e`. Run the separate
[local search benchmark](docs/load-testing.md) against the PostgreSQL launcher.
