# Market data and adapter contract

## Local sources

The directory loader reads [Nasdaq Trader symbol files](https://www.nasdaqtrader.com/trader.aspx?id=symboldirdefs)
and [Upstox instrument files](https://upstox.com/developer/api-documentation/instruments/).
It selects supported US and Indian equity listings. Exchange filters and provider
coverage can exclude securities. Counts change with new and inactive listings.
A ticker can have multiple listings. Check the exchange before selecting it.

Local charts use yfinance daily bars. Statements use Yahoo Finance or, with a
configured SEC contact, US filings. News comes from RSS. Check the latest
trading date separately from the retrieval time. A chart can have current
retrieval metadata and an older close. The [yfinance README](https://github.com/ranaroussi/yfinance/blob/main/README.md)
describes personal use. Confirm rights for every source before public use,
including showing charts, storing data, exporting reports and using models.

## Production integration

Set the backend's `MARKET_DATA_URL` to the adapter's HTTPS base URL, such as
`https://feed.example.org/v1`, and `MARKET_DATA_TOKEN` to its bearer token.
The app appends the paths below. The adapter translates your vendor's API and
identifiers into these contracts. Keep tokens out of URLs, frontend settings
and returned evidence. Validate coverage with a staging account first.

Requests use GET and an Authorization bearer header. Each response must be a
JSON object, HTTP 200, at most 8,000,000 bytes. Redirects are rejected. The
socket timeout is eight seconds. Use HTTP 429 to indicate throttling. When
the adapter is configured, the app uses it for all five endpoints. A failed
provider request never switches to fixtures or a public provider.

### Listings and search

- `/listings?cursor=&limit=2000` supplies the active directory. Return a string
  cursor to continue. Omit it or return null on the last page. Use a consistent
  snapshot across pages and avoid repeating cursors.
- `/search?q=Shopify&limit=20` supplies additional candidates on a local miss.
  Return an empty items array for a successful lookup with no matches.

Both responses use this shape. Supply the exchange ticker without an Indian
suffix, its company name and optionally a sector shared across peers.

```json
{
  "items": [
    {"symbol": "SHOP", "exchange": "NASDAQ", "name": "Shopify Inc.", "sector": "Information Technology"},
    {"symbol": "SUZLON", "exchange": "NSE", "name": "Suzlon Energy Limited"}
  ],
  "next_cursor": null
}
```

| Exchange | Currency | Time zone | Provider symbol |
| --- | --- | --- | --- |
| NASDAQ, NYSE | USD | America/New_York | Replace class dots with dashes, e.g. BRK-B |
| NSE | INR | Asia/Kolkata | Add .NS |
| BSE | INR | Asia/Kolkata | Add .BO |

### Daily prices

`/prices?symbol=SUZLON.NS&exchange=NSE&period=1Y` accepts 1Y, 2Y or 5Y.
Return up to 2,500 unadjusted daily bars within the requested window through
the exchange-local capture date. Supply a positive adjusted close when
available, otherwise null. Use an ISO timestamp with offset and a public HTTPS
evidence URL without credentials, query or fragment. A successful response
with no prices has an empty bars array. This example uses illustrative values.

```json
{
  "symbol": "SUZLON.NS",
  "exchange": "NSE",
  "currency": "INR",
  "timezone": "Asia/Kolkata",
  "captured_at": "2025-09-01T12:00:00Z",
  "source_url": "https://example.org/markets/nse/suzlon",
  "bars": [
    {"date":"2025-09-01","open":10,"high":12,"low":9,"close":11,"adj_close":11,"volume":1000,"is_adjusted":false}
  ]
}
```

For `/fundamentals` and `/news`, see the [specialist contracts](feed-specialists.md).
The executable contracts live in [gateway.py](../backend/app/providers/gateway.py),
[feed_contracts.py](../backend/app/providers/feed_contracts.py) and
[listings.py](../backend/app/providers/listings.py).

## Refresh and failure behavior

Directory updates preserve instrument IDs, so existing watchlists and reports
continue to reference the listing. Each complete directory is applied in a
transaction. An empty directory or a drop greater than 20% preserves the
previous directory and returns a failed sync. Investigate the feed before
attempting a large deliberate removal. A removed entry becomes inactive.

Public search results are cached for 30 seconds per process. Discovery responses
are cached for five minutes. Authenticated prices use the latest validated
snapshot for that feed, instrument and period for 15 minutes by default.
Manual refresh has a 30-second shared cooldown. Overlapping price windows
retain independent snapshots. PostgreSQL locks coordinate concurrent fills.
Provider errors surface as unavailable data. Only offline test processes
can select recorded data, and production images exclude the fixture files.
