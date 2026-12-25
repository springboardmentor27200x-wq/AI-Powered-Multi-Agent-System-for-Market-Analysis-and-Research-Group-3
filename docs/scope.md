# Project scope — Milestone 1

> Historical milestone notes. Use the [current setup](../README.md) and [live feed guide](providers.md) to run this version.

## Problem

Investors and students researching a listed company have to reconcile price data,
financial statements and news across several sites, each with different units,
currencies and update times. The finished project (Milestones 2-4) automates that
collection with specialised agents under a supervisor. Milestone 1 builds the part
everything else depends on: identity, a canonical instrument registry, validated
historical prices, and the schema the agents will write into.

**Milestone 1 in one sentence:** a signed-in user can search any of 50 seeded
instruments across two markets, request 1/2/5 years of daily OHLCV, and see both a
chart and an explicit data-quality report for exactly what was stored.

## Supported markets

| Market | Exchanges | Currency | Timezone | Provider symbol form |
| --- | --- | --- | --- | --- |
| US | NYSE, NASDAQ | USD | `America/New_York` | `AAPL` |
| India | NSE, BSE | INR | `Asia/Kolkata` | `RELIANCE.NS`, `TCS.BO` |

Both markets are served by one `PriceProvider` interface with a registry-selected
adapter. The exchange suffix is data (`instruments.provider_symbol`), never string
manipulation in business logic.

A market *selector* exists in the API (`/api/instruments/search?market=US`); the UI
searches both markets by default so a user can compare the two.

## Initial universe (50 instruments)

Selection rule: large, liquid listings with long price histories and continuous
news coverage, so later milestones have material to analyse. 25 US + 25 India.

### United States (25)

| # | Symbol | Company | Exchange | Sector | Provider symbol |
| --- | --- | --- | --- | --- | --- |
| 1 | AAPL | Apple Inc. | NASDAQ | Information Technology | AAPL |
| 2 | MSFT | Microsoft Corporation | NASDAQ | Information Technology | MSFT |
| 3 | GOOGL | Alphabet Inc. | NASDAQ | Communication Services | GOOGL |
| 4 | AMZN | Amazon.com Inc. | NASDAQ | Consumer Discretionary | AMZN |
| 5 | NVDA | NVIDIA Corporation | NASDAQ | Information Technology | NVDA |
| 6 | META | Meta Platforms Inc. | NASDAQ | Communication Services | META |
| 7 | TSLA | Tesla Inc. | NASDAQ | Consumer Discretionary | TSLA |
| 8 | NFLX | Netflix Inc. | NASDAQ | Communication Services | NFLX |
| 9 | AMD | Advanced Micro Devices Inc. | NASDAQ | Information Technology | AMD |
| 10 | INTC | Intel Corporation | NASDAQ | Information Technology | INTC |
| 11 | CSCO | Cisco Systems Inc. | NASDAQ | Information Technology | CSCO |
| 12 | JPM | JPMorgan Chase & Co. | NYSE | Financials | JPM |
| 13 | V | Visa Inc. | NYSE | Financials | V |
| 14 | JNJ | Johnson & Johnson | NYSE | Health Care | JNJ |
| 15 | WMT | Walmart Inc. | NYSE | Consumer Staples | WMT |
| 16 | PG | Procter & Gamble Co. | NYSE | Consumer Staples | PG |
| 17 | XOM | Exxon Mobil Corporation | NYSE | Energy | XOM |
| 18 | UNH | UnitedHealth Group Inc. | NYSE | Health Care | UNH |
| 19 | HD | Home Depot Inc. | NYSE | Consumer Discretionary | HD |
| 20 | MA | Mastercard Inc. | NYSE | Financials | MA |
| 21 | DIS | Walt Disney Co. | NYSE | Communication Services | DIS |
| 22 | PFE | Pfizer Inc. | NYSE | Health Care | PFE |
| 23 | KO | Coca-Cola Co. | NYSE | Consumer Staples | KO |
| 24 | PEP | PepsiCo Inc. | NYSE | Consumer Staples | PEP |
| 25 | BA | Boeing Co. | NYSE | Industrials | BA |

### India (25)

| # | Symbol | Company | Exchange | Sector | Provider symbol |
| --- | --- | --- | --- | --- | --- |
| 1 | RELIANCE | Reliance Industries Ltd | NSE | Energy | RELIANCE.NS |
| 2 | TCS | Tata Consultancy Services Ltd | NSE | Information Technology | TCS.NS |
| 3 | HDFCBANK | HDFC Bank Ltd | NSE | Financials | HDFCBANK.NS |
| 4 | INFY | Infosys Ltd | NSE | Information Technology | INFY.NS |
| 5 | ICICIBANK | ICICI Bank Ltd | NSE | Financials | ICICIBANK.NS |
| 6 | HINDUNILVR | Hindustan Unilever Ltd | NSE | Consumer Staples | HINDUNILVR.NS |
| 7 | SBIN | State Bank of India | NSE | Financials | SBIN.NS |
| 8 | BHARTIARTL | Bharti Airtel Ltd | NSE | Communication Services | BHARTIARTL.NS |
| 9 | ITC | ITC Ltd | NSE | Consumer Staples | ITC.NS |
| 10 | KOTAKBANK | Kotak Mahindra Bank Ltd | NSE | Financials | KOTAKBANK.NS |
| 11 | LT | Larsen & Toubro Ltd | NSE | Industrials | LT.NS |
| 12 | AXISBANK | Axis Bank Ltd | NSE | Financials | AXISBANK.NS |
| 13 | ASIANPAINT | Asian Paints Ltd | NSE | Consumer Discretionary | ASIANPAINT.NS |
| 14 | MARUTI | Maruti Suzuki India Ltd | NSE | Consumer Discretionary | MARUTI.NS |
| 15 | TITAN | Titan Company Ltd | NSE | Consumer Discretionary | TITAN.NS |
| 16 | ULTRACEMCO | UltraTech Cement Ltd | NSE | Materials | ULTRACEMCO.NS |
| 17 | WIPRO | Wipro Ltd | NSE | Information Technology | WIPRO.NS |
| 18 | NESTLEIND | Nestle India Ltd | NSE | Consumer Staples | NESTLEIND.NS |
| 19 | POWERGRID | Power Grid Corporation of India Ltd | NSE | Utilities | POWERGRID.NS |
| 20 | NTPC | NTPC Ltd | NSE | Utilities | NTPC.NS |
| 21 | SUNPHARMA | Sun Pharmaceutical Industries Ltd | NSE | Health Care | SUNPHARMA.NS |
| 22 | TATASTEEL | Tata Steel Ltd | NSE | Materials | TATASTEEL.NS |
| 23 | BAJFINANCE | Bajaj Finance Ltd | NSE | Financials | BAJFINANCE.NS |
| 24 | ADANIENT | Adani Enterprises Ltd | NSE | Industrials | ADANIENT.NS |
| 25 | HCLTECH | HCL Technologies Ltd | NSE | Information Technology | HCLTECH.NS |

### Analysis periods

| Period | Use |
| --- | --- |
| `1Y` | Recent trend, enough bars for a 200-day SMA |
| `2Y` | **Default.** Balances signal against download size |
| `5Y` | Full cycle view, long-horizon volatility |

Daily bars only. Intraday intervals are out of scope: the free provider's intraday
history is short and unreliable, and no Milestone 1 requirement needs it.

## Scope boundary

In scope for Milestone 1:

- Registration/login/logout, JWT access cookie, rotating refresh tokens
- Canonical instrument registry + type-ahead search
- Historical OHLCV retrieval with validation and a persisted quality report
- React dashboard shell: auth pages, search, price chart, quality panel
- Alembic-managed schema for all ten tables, including those used in M2-M4

Out of scope for Milestone 1 (scheduled later, tables already exist):

- Fundamental, technical, news/sentiment and risk agents; LangGraph orchestration
- Report generation, PDF export, watchlist endpoints
- Email verification and password reset (both need a transactional email provider)

## Known limitations (declared, not hidden)

1. **Unofficial data source.** Yahoo Finance via `yfinance` is not a licensed feed.
   Quotes are delayed, the API is undocumented and rate limited, and its terms
   forbid redistribution. This is acceptable for coursework and is recorded in
   `docs/providers.md` with alternatives.
2. **No exchange holiday calendar.** Calendar-gap detection compares against
   weekdays, so market holidays can appear as gaps. A holiday calendar is a
   Milestone 2 refinement; findings are advisory, and status degrades rather than
   silently discarding data.
3. **Partial coverage of the universe.** Offline fixtures are committed for four
   instruments (AAPL, MSFT, RELIANCE, TCS). Any other symbol needs either network
   access in `live` mode or a fixture recorded with `python -m app.cli record`.
4. **Adjusted prices are stored but not charted.** `close` is the provider's raw
   close and `adj_close` is retained; indicator work in Milestone 2 uses the
   adjusted series. The API states this explicitly via `price_basis: "raw"`.
5. **PostgreSQL path is authored, not executed.** This machine has no Docker, so
   only SQLite was verified end to end. The schema and migrations avoid
   SQLite-specific SQL.

## Ethical and legal framing

The application produces *research information*, not investment advice. Every
figure in a Milestone 4 report must be attributable to a stored source document.
Market data is displayed with its provider, retrieval timestamp and validation
status so a reader can judge freshness and completeness. No scraping of sources
whose terms forbid it, and no redistribution of raw provider data.
