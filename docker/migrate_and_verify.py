"""Controlled container maintenance migration & least-privilege verification entrypoint.

Intended strictly for explicit maintenance execution (`docker compose --profile migrate run --rm migrate`).
Never invoked automatically by the runtime backend application container.
"""

import os
import subprocess
import sys
from urllib.parse import urlparse
from sqlalchemy import create_engine, text
from backend.app.db.session import verify_database_schema


def main() -> int:
    db_url = (os.environ.get("DATABASE_URL") or "").strip()
    if not db_url:
        print("ERROR: DATABASE_URL must be set explicitly for migration runner.", file=sys.stderr)
        return 2

    parsed = urlparse(db_url.replace("postgresql+psycopg2://", "postgresql://"))
    db_name = (parsed.path or "").lstrip("/")
    host = (parsed.hostname or "").lower()

    if db_name == "stock_analyst" or host in ("127.0.0.1", "localhost"):
        print(
            f"FAIL-SAFE ABORT: Refusing migration on host='{host}', db='{db_name}'. "
            "Container migrations must target the isolated Compose database.",
            file=sys.stderr,
        )
        return 2

    eng = create_engine(db_url, pool_pre_ping=True)
    try:
        with eng.connect() as conn:
            row = conn.execute(
                text("SELECT current_database(), current_user, (SELECT rolsuper FROM pg_roles WHERE rolname = current_user)")
            ).fetchone()
            actual_db, actual_user, is_super = row[0], row[1], bool(row[2])
            if actual_user != "equitylens_migrator" or is_super:
                print(
                    f"FAIL-SAFE ABORT: Expected non-superuser equitylens_migrator, got user='{actual_user}' (rolsuper={is_super}).",
                    file=sys.stderr,
                )
                return 2
            print(f"Verified isolated migration target: db={actual_db}, role={actual_user}, rolsuper={is_super}")

        res = subprocess.run(["alembic", "-c", "backend/alembic.ini", "upgrade", "head"], check=False)
        if res.returncode != 0:
            return res.returncode

        with eng.begin() as conn:
            conn.execute(text("REVOKE ALL ON TABLE public.alembic_version FROM PUBLIC, equitylens_app"))
            conn.execute(text("GRANT SELECT ON TABLE public.alembic_version TO equitylens_app"))
            conn.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO equitylens_app"))
            conn.execute(text("REVOKE INSERT, UPDATE, DELETE ON TABLE public.alembic_version FROM equitylens_app"))
            conn.execute(text("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO equitylens_app"))

        schema = verify_database_schema(target_engine=eng)
        print(f"Post-migration schema check: {schema}")
        return 0 if schema.get("compatible") else 1
    finally:
        eng.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
