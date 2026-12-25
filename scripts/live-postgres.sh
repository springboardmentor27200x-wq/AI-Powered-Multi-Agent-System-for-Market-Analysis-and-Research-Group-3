#!/usr/bin/env bash
# Local live server with its own private PostgreSQL cluster.
set -eu
cd "$(dirname "$0")/.."
umask 077
state="$PWD/.postgres-live"
data="$state/data"
mkdir -p "$state"
if [ ! -f "$data/PG_VERSION" ]; then
  initdb -D "$data" --auth-local=peer --auth-host=reject -E UTF8 --locale=C
fi
if pg_ctl -D "$data" status >/dev/null; then
  if [ -f "$state/launcher.pid" ] && kill -0 "$(cat "$state/launcher.pid")" 2>/dev/null; then
    echo "The local app is already running. Use make stop-local before restarting." >&2
    exit 1
  fi
  # A terminated terminal may leave just our private postmaster running.
  socket_dir=$(sed -n '5p' "$data/postmaster.pid")
  test -S "$socket_dir/.s.PGSQL.5432"
else
  socket_dir=$(mktemp -d /tmp/research-pg.XXXXXXXX)
  pg_ctl -D "$data" -l "$state/postgres.log" -o "-c listen_addresses='' -k $socket_dir" start
fi
echo "$$" > "$state/launcher.pid"
cleanup() {
  if [ -n "${web_pid:-}" ]; then kill "$web_pid" 2>/dev/null || true; fi
  if [ -n "${api_pid:-}" ]; then kill "$api_pid" 2>/dev/null || true; fi
  wait || true
  pg_ctl -D "$data" stop -m fast
  rmdir "$socket_dir"
  rm -f "$state/launcher.pid"
}
trap cleanup EXIT
trap 'exit 0' INT TERM
rm -f "$state/stop"
export PGHOST="$socket_dir" PGPORT=5432 PGUSER="$(id -un)"
if [ "$(psql -XAt -d postgres -c "SELECT 1 FROM pg_database WHERE datname='research'")" != 1 ]; then
  createdb research
fi
export DATABASE_URL="postgresql+psycopg:///research?host=$socket_dir"
export ENVIRONMENT=development COOKIE_SECURE=false COOKIE_SAMESITE=lax
export PROVIDER_MODE=live LANGSMITH_TRACING=false LANGCHAIN_TRACING_V2=false
export VITE_API_BASE_URL='' VITE_PROXY_TARGET=http://127.0.0.1:8000
export JWT_SECRET="$(openssl rand -hex 32)"
(cd backend && uv run alembic upgrade head
 uv run python -m app.cli seed || echo "Catalog refresh incomplete. Keeping existing listings and on-demand search." >&2)
(cd frontend && npm run build)
(cd backend && exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000) &
api_pid=$!
(cd frontend && exec node_modules/.bin/vite preview --host 127.0.0.1 --port 5173 --strictPort) &
web_pid=$!
while [ ! -f "$state/stop" ]; do
  kill -0 "$web_pid" && kill -0 "$api_pid" || exit 1
  sleep 1
done
