# Milestone 2 verification

> Historical milestone notes. Use the [current setup](../README.md) and [live feed guide](providers.md) to run this version.

## Current acceptance checks

Run `make db` to upgrade an existing database. In recorded mode, AAPL and RELIANCE
have inputs for all four analyses, MSFT and TCS have technical and price-risk inputs,
and the other 46 listings require a live source. The search menu shows this coverage.
The research brief is available in the dashboard and at `POST /api/instruments/{id}/research`.

On 25 November 2026, separate live 1Y runs for AAPL and RELIANCE completed all four
sections with price fallback disabled. Each returned six annual financial ratios.
The AAPL digest included 20 direct Apple Newsroom announcements.

Separate calculations from the annual statement rows agreed on net margin, revenue
growth and ROE for AAPL, RELIANCE, TCS and INFY. The TCS–INFY peer margins also
matched. Infosys reports these figures in USD and its NSE shares trade in INR.
The agent keeps its operating ratios and omits mixed-currency valuation multiples.

A Chrome smoke test registered a temporary user, checked offline coverage, ran AAPL
research, displayed its chart and switched periods on a 390-pixel-wide screen.

The offline suite checks ratios and indicator reference values, drawdown and volatility,
dated sources, peer comparisons, fallback attribution, capture times, and cross-mode caches.
Run `make check` to reproduce it.

## Earlier verification

On 21 November 2026, all four agents ran independently against a newly migrated
and seeded SQLite database for AAPL and RELIANCE. From `backend/`, run
`uv run python -m app.cli AGENT SYMBOL`, substituting `fundamentals`,
`technical`, `news`, or `risk` and either symbol.

| Check | Observed result |
| --- | --- |
| Recorded fundamentals and news | Both symbols returned structured success results with explicitly synthetic sources. |
| Recorded technical and risk | Both symbols returned indicators and metrics with partial status. The price quality report flagged staleness. |
| Authenticated browser | Chrome rendered adjusted close with SMA and EMA, RSI, and MACD with signal and histogram for both listings. Switching to 1Y updated the plotted window. |
| Project checks | Ruff passed, 160 backend tests passed, frontend oxlint and Vitest passed, and the production frontend built with the finance-only Plotly bundle. |
| Live news | The AAPL Google News RSS retry returned 94 dated headlines. |
| Live fundamentals | RELIANCE returned no annual statements. AAPL requires a configured SEC_USER_AGENT with an application name and contact. Live financial ratios remain unverified. |

## Live Chrome verification, 21 November 2026

A headless Chrome session used the research dashboard with a fresh seeded SQLite
database, live yfinance prices and recorded fallback disabled. Every tested
price window ended on 20 November 2026 with an OK data-quality report.

| Listing | 1Y bars | 2Y bars | 5Y bars |
| --- | ---: | ---: | ---: |
| AAPL | 251 | 501 | 1,255 |
| NVDA | — | 501 | — |
| JPM | — | 501 | — |
| RELIANCE | 248 | 496 | 1,237 |
| TCS | — | 496 | — |
| INFY | — | 496 | — |

All ten symbol/period combinations rendered moving averages, RSI and MACD
with numeric traces. Revisiting 2Y for AAPL and RELIANCE used the cache.
Registration, unauthenticated redirect, ticker search, logout and login
back to the selected listing passed. At 390 × 844, resizing briefly showed
horizontal overflow. After 900 ms and on a fresh mobile-width load, the INFY
page measured 390 px wide. Fundamentals, news and risk currently run via CLI.
