"""Alembic environment.

The database URL comes from :class:`app.config.Settings`, so migrations always
target the same database the application uses.
"""

import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import JSON, engine_from_config, pool

from alembic import context

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import get_settings  # noqa: E402
from app.models import Base  # noqa: E402

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

target_metadata = Base.metadata


def _compare_default(ctx, column, _model_column, stored, _default, expected):
    # PostgreSQL has no equality operator for JSON. Alembic would execute
    # SELECT '[]'::json = '[]', which aborts the entire migration check.
    if ctx.dialect.name == "postgresql" and isinstance(column.type, JSON):
        return (stored.removesuffix("::json").strip("'") if stored else stored) != expected
    return None


def _configure(connection, **kwargs) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        compare_server_default=_compare_default,
        render_as_batch=connection.dialect.name == "sqlite",
        **kwargs,
    )


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _configure(connection)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
