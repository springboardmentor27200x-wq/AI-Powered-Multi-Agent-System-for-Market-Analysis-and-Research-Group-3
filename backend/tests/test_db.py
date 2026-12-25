from sqlalchemy import text

from app.db import get_engine


def test_sqlite_uses_wal_and_waits_for_writers(app_settings):
    with get_engine().connect() as connection:
        assert connection.execute(text("PRAGMA journal_mode")).scalar() == "wal"
        assert connection.execute(text("PRAGMA busy_timeout")).scalar() == 30000
        assert connection.execute(text("PRAGMA foreign_keys")).scalar() == 1
