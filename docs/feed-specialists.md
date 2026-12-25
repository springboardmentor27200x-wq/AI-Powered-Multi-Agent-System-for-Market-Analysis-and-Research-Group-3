# Licensed feed contract for statements and news

When the backend has `MARKET_DATA_URL` and `MARKET_DATA_TOKEN`, both specialists
use the configured HTTPS adapter exclusively. The server sends a bearer token in
the Authorization header. The adapter must return JSON objects matching the
[response models](../backend/app/providers/feed_contracts.py). Failure, missing
coverage or an invalid response leaves the affected research section unavailable.
Neither specialist falls back to a public feed in this configuration.

Both requests include the catalog's provider symbol, uppercase exchange and
inclusive UTC cutoff date. For example, an NSE request may send
`symbol=RELIANCE.NS&exchange=NSE`. Echo the symbol and exchange exactly. Only
return information available by the cutoff. The illustrative payloads below
use synthetic numbers and reserved example URLs.

## Annual statements

`GET /fundamentals?symbol=AAPL&exchange=NASDAQ&as_of=2025-10-31`

```json
{
  "symbol": "AAPL",
  "exchange": "NASDAQ",
  "sector": "Information Technology",
  "statements": [
    {"fiscal_year_end": "2025-09-30", "revenue": 100, "income": 10, "equity": 40, "debt": 5},
    {"fiscal_year_end": "2024-09-30", "revenue": 80, "income": 12, "equity": 30}
  ],
  "source": {
    "title": "Annual statements",
    "url": "https://example.org/statements",
    "currency": "USD",
    "retrieved_at": "2025-10-31T12:00:00Z"
  },
  "market_cap": 80,
  "market_cap_source": {
    "title": "Current market capitalization",
    "url": "https://example.org/market-cap",
    "currency": "USD",
    "retrieved_at": "2025-10-31T12:00:00Z"
  }
}
```

- Supply one to 50 annual periods with unique fiscal year ends. Include two
  comparable years for growth and return on average equity. Use whole currency
  units and three-letter uppercase currency codes. The statement source must
  cover all supplied years.
- Missing revenue, net income (`income`), total debt and book equity may be
  omitted or null. The optional `operating_revenue` field supports growth when
  total revenue is unavailable. Use finite numbers.
- Supply market capitalization as of the cutoff together with its source, or
  omit both fields. The specialist computes valuation multiples only when the
  listing, market capitalization and statements use the same currency.
- The optional sector supports comparisons when the listing lacks a sector in
  the catalog. Use catalog sector names. Each live run looks up at most two
  active peer candidates, favoring configured pairs and the same market.
  Comparisons require year ends within 93 days. The resulting sample represents
  just those peers.

## News

`GET /news?symbol=AAPL&exchange=NASDAQ&as_of=2025-10-31&period=1Y`

```json
{
  "symbol": "AAPL",
  "exchange": "NASDAQ",
  "items": [
    {
      "source": {
        "title": "Earnings beat estimates",
        "publisher": "Example News",
        "url": "https://example.org/earnings",
        "published_at": "2025-10-30T12:00:00Z",
        "retrieved_at": "2025-10-31T00:00:00Z"
      },
      "excerpt": "The company reported stronger earnings.",
      "official": false
    }
  ]
}
```

The adapter selects issuer-specific headlines for `1Y`, `2Y` or `5Y`. Supply up
to 100 items or an empty list for no coverage. Each item needs a publisher,
title, URL, retrieval time and a publication or update time. Use `updated_at`
for an update. Only issuer announcements should set `official` to true.
The optional excerpt is plain text of up to 2,000 characters. The headline
is used when the excerpt is absent. The service deduplicates headlines and
URLs, enforces the requested dates and reports the latest 20 matching items.

## Operating limits

Use timezone-aware ISO 8601 timestamps. Source links and titles appear in saved
reports, so provide stable public HTTP(S) links without credentials or private
query parameters. The adapter should ensure the data license covers these uses.

Each API process shares public provider snapshots across requests. The statement
cache holds up to 256 snapshots for 30 minutes. The licensed news cache holds
up to 64 snapshots for five minutes. Concurrent requests for the same snapshot
share a fetch and receive separate copies with the original retrieval times.
There are up to three statement and four licensed news loads in flight per
process. A provider rate-limit signal pauses new loads for that cache for one
minute. Enforce any shared quota across replicas at the adapter.

Run `cd backend && uv run pytest tests/test_specialist_feeds.py` to check the
adapter boundary, failure handling and cache behavior without external calls.
These checks use mocked responses. A live provider requires a separately
configured adapter and credentials.
