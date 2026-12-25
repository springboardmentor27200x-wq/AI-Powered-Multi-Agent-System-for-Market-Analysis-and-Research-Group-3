# Local catalog search check

Start `make live-postgres` and wait for API readiness and directory sync. With
Node 24 and the PostgreSQL tools on your path, run this from the checkout root.

```sh
node scripts/check-load.mjs
```

The script targets only the API at `127.0.0.1:8000` and refuses HTTP redirects.
Keep that port dedicated to this checkout and avoid syncing the catalog during
the check. A read-only query against the local PostgreSQL socket verifies the
12 symbols across Nasdaq, NYSE, NSE and BSE before issuing requests. This
keeps searches on existing listings so the test avoids provider traffic.

Each run registers two disposable accounts under `example.com`, warms each
session with the 12 queries and logs out afterward. Account rows remain in the
local database and signups count toward the per-IP registration limit. The
script never saves credentials. Leave room for other people testing registration.

## Reading the results

The timed run issues 1,000 authenticated searches with up to 24 requests in
flight. Each request uses the dashboard's 25-result page size. The script
checks that the first result matches the expected instrument ID and reports
errors separately. Throughput counts successful searches divided by elapsed
time. Percentiles use the nearest rank among successful responses, including
local HTTP transport, response parsing and result validation. A failed check
sets a nonzero exit code.

A baseline run before caching against a 13,807-listing PostgreSQL catalog returned 1,000
correct first results with zero errors in 1.424 seconds. That run measured
702.2 successful searches per second, with p50 of 32.3 ms, p95 of 50.9 ms
and p99 of 67.4 ms.

After enabling the 30-second public search cache and refreshing the directory
to 13,673 active listings, all 1,000 searches passed again in 0.981 seconds.
Throughput was 1,019 searches per second, with p50 of 22.3 ms, p95 of 29.6 ms
and p99 of 63.1 ms. The listing count changed between these observations.
Timing varies with the host, catalog, caches and other traffic.

This measures repeated searches by two sessions. It cannot establish how
many simultaneous users can run reports. Before launch, test a production-like
staging stack with realistic session counts, unique queries, watchlists,
price requests, report generation and slow or rate-limited feed responses.
Use an approved feed test environment and monitor database pool waits,
queue age, error rates, provider quotas and recovery under sustained load.
