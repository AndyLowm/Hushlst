"""Alembic runs this file for every command (upgrade, downgrade, revision --autogenerate).

It tells Alembic two things:
1. What the tables *should* look like: SQLModel.metadata, filled in by importing app.models.
2. Which database to talk to: the app's own engine, so ENVIRONMENT picks SQLite or Supabase
   exactly as it does for the app.
"""

from logging.config import fileConfig

from alembic import context
from sqlmodel import SQLModel

import app.models  # noqa: F401  registers every table on SQLModel.metadata
from app.dependencies.config import settings
from app.dependencies.database import engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = SQLModel.metadata

# Shared options for both modes:
# - render_as_batch: SQLite can't ALTER most things, so Alembic rebuilds the table instead.
# - compare_type: notice when a column's type changes, not just added/removed columns.
CONFIGURE_OPTS = dict(target_metadata=target_metadata, render_as_batch=True, compare_type=True)


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: print the SQL instead of running it."""
    context.configure(
        url=settings.sqlalchemy_url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **CONFIGURE_OPTS,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Normal mode: connect to the database and apply the migrations."""
    with engine.connect() as connection:
        context.configure(connection=connection, **CONFIGURE_OPTS)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
