#!/bin/sh
set -eu

# Runs only on brand-new isolated Docker PostgreSQL volume initialization.
# Provisions separate non-superuser migrator and runtime DML-only app roles.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v migrator_pw="$EQUITYLENS_MIGRATOR_PASSWORD" \
    -v app_pw="$EQUITYLENS_APP_PASSWORD" \
    -v db_name="$POSTGRES_DB" <<'EOSQL'
CREATE ROLE equitylens_migrator WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'migrator_pw';
CREATE ROLE equitylens_app WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD :'app_pw';

REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

ALTER DATABASE :"db_name" OWNER TO equitylens_migrator;
ALTER SCHEMA public OWNER TO equitylens_migrator;

GRANT ALL PRIVILEGES ON DATABASE :"db_name" TO equitylens_migrator;
GRANT ALL PRIVILEGES ON SCHEMA public TO equitylens_migrator;

GRANT CONNECT ON DATABASE :"db_name" TO equitylens_app;
GRANT USAGE ON SCHEMA public TO equitylens_app;

ALTER DEFAULT PRIVILEGES FOR ROLE equitylens_migrator IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO equitylens_app;
ALTER DEFAULT PRIVILEGES FOR ROLE equitylens_migrator IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO equitylens_app;
EOSQL
