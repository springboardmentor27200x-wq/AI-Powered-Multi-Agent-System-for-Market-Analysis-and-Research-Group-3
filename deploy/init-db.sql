-- Runs once for a new cluster. The API can migrate its own schema without
-- access to the PostgreSQL superuser password.
\getenv app_password APP_DB_PASSWORD
CREATE ROLE research LOGIN PASSWORD :'app_password';
GRANT CREATE ON SCHEMA public TO research;
