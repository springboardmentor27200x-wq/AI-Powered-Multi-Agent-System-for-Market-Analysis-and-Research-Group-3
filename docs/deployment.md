# Deploy with HTTPS, PostgreSQL and a licensed market feed

The [Compose stack](../docker-compose.yml) targets one Linux host with Docker
Engine and Compose v2. Caddy serves the production dashboard and proxies
`/api/*` to FastAPI. Only Caddy publishes host ports. PostgreSQL 17 runs on an
internal network. The API uses a non-root account and a database role that owns
the application tables without superuser rights.

## Before opening registration

- Arrange data rights for your audience, exchanges, caching, chart display,
  downloadable reports and any model processing. Configure an HTTPS adapter
  that implements the app's [listings, search, daily prices](providers.md),
  [fundamentals and news](feed-specialists.md) contracts. A vendor API key
  alone cannot translate a different API response format.
- Compose requires both `MARKET_DATA_URL` and `MARKET_DATA_TOKEN`. Keep the
  token server-side. Use `make live-postgres` for local testing without an
  adapter. Production images exclude the test catalog and price fixtures.
- Set spending and request ceilings with the adapter and any model provider.
  Review the [worker and per-user limits](multiuser.md). Account registration
  is open to visitors with access to the site. Keep staging private while
  testing data availability, access controls and load.
- Use a fresh production database or review the provenance of existing
  listings and saved reports before migrating them. Keep the Compose project
  name stable to retain volume names across updates.

## Start the stack

1. Point the DNS hostname at your host. Allow inbound TCP 80 and 443 and
   outbound HTTPS for certificate issuance, the feed and optional model
   requests. Keep ports 8000 and 5432 private. Only trusted services should
   share the API networks because Uvicorn accepts forwarded client headers.

2. From the checkout, prepare the root `.env`. This file is separate from
   `backend/.env`. The following command preserves an existing file.

   ```bash
   umask 077
   if [ ! -e .env ]; then
     echo 'SITE_HOST=localhost' > .env
     for name in JWT_SECRET POSTGRES_PASSWORD APP_DB_PASSWORD; do
       echo "$name=$(openssl rand -hex 32)" >> .env
     done
     printf 'MARKET_DATA_URL=\nMARKET_DATA_TOKEN=\n' >> .env
   fi
   ```

3. In a private editor set the bare lowercase `SITE_HOST`, such as
   `research.example.org`, the adapter HTTPS base URL and the token without a
   Bearer prefix. Keep `localhost` for a local TLS check. For other options see
   [the environment example](../.env.example). Leaving `GEMINI_API_KEY` blank
   generates summaries using rules applied to the live evidence. Keep
   credentials out of version control, frontend builds and shared logs.

4. Start the stack. The API applies migrations on startup. The separate
   `catalog` service starts after API readiness, refreshes listings every 24
   hours and retries failed synchronizations after 15 minutes.

   ```bash
   docker compose config --quiet
   docker compose up -d --build --wait --wait-timeout 180
   docker compose ps
   docker compose exec -T api alembic check
   docker compose logs --tail 20 catalog
   ```

5. Verify the health endpoint on the configured domain.

   ```bash
   curl -fsS https://research.example.org/api/health
   ```

   For localhost, use Caddy's local root certificate for this request.

   ```bash
   docker compose cp web:/data/caddy/pki/authorities/local/root.crt ./localhost.crt.local
   curl --cacert ./localhost.crt.local -fsS https://localhost/api/health
   ```

   Expect `status` and `database` to be `ok` and `provider_mode` to be `live`.
   These checks establish API and database readiness. Verify the feed separately
   by checking for a successful catalog sync and comparing active listing counts
   with the adapter's expected coverage.

   ```bash
   docker compose exec -T db psql -U postgres -d stock_research \
     -c 'SELECT exchange, count(*) FROM instruments WHERE is_active GROUP BY exchange;'
   ```

## Validate the user experience

Register, search for a covered listing in each market and open the price chart.
Check the latest trading date, retrieval time, currency and source. Add a
listing to the watchlist, run research, save a report, follow evidence links
and download the Markdown export. Restart with `docker compose restart api`
and reopen the saved report after the API becomes healthy. Verify a second
account cannot access the first account's report.

A failed directory download preserves the previous successful directory.
Search can query the adapter for missing listings. After fixing adapter
configuration, run `docker compose up -d --wait` to apply changed settings.
To trigger a new sync immediately, restart the single catalog service with
`docker compose restart catalog`. Check `docker compose logs --tail 100 api web catalog`
when diagnosing outages. Monitor feed freshness independently of API uptime.

## Operate and upgrade

- The `postgres17` volume holds user data and `certificates` holds Caddy keys.
  `docker compose down` preserves both. Avoid volume deletion. Local SQLite
  files and earlier prototype volumes require a separate migration.
- Before upgrades, back up the database to protected storage. Run
  `docker compose exec -T db pg_dump -U postgres -Fc stock_research > research.dump.local`
  and test restoration on a separate database. Rebuild with the startup command
  above. Test schema compatibility before rolling back application code.
- Database initialization scripts run only for empty volumes. To rotate a
  database password, use `\password` for the corresponding role in
  `docker compose exec db psql -U postgres`, then update the matching secret.
- Start with one API process. Report worker counts and PostgreSQL connection
  pools multiply per process. Request counters and task coordination use
  PostgreSQL. Run migrations once before starting additional replicas and keep
  one catalog scheduler. Load test with realistic cache misses, report jobs,
  provider quotas and account traffic before increasing audience size.
- The [CI workflow template](ci.yml) is inactive in this submission. To enable it
  in a standalone repository, place it at `.github/workflows/ci.yml`.
  It runs an isolated PostgreSQL browser test and
  separately checks Compose startup, migrations, TLS, dashboard routes and API
  readiness with the catalog scheduler disabled. Validate the licensed adapter
  in staging with credentials and permitted data before opening the site.
