"""
Vibely Backend - Alembic Environment

Configures Alembic to run migrations against the async PostgreSQL engine,
using the same Base.metadata as the application so --autogenerate can
detect model changes.

Database credentials come from settings.DATABASE_URL and are not
hardcoded here.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import settings
from app.database.base import Base
import app.model  # noqa: F401 - imports all models and registers their metadata


# ----------------------------------------------------------------------
# Alembic Config object
# ----------------------------------------------------------------------

config = context.config


# ----------------------------------------------------------------------
# Logging
# ----------------------------------------------------------------------

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


# ----------------------------------------------------------------------
# Target metadata
# ----------------------------------------------------------------------
# app.model imports all ORM models through model/__init__.py.
# Therefore all model tables are registered in Base.metadata.

target_metadata = Base.metadata


# ----------------------------------------------------------------------
# Database URL
# ----------------------------------------------------------------------
# Use the same DATABASE_URL configured for the application.

config.set_main_option(
    "sqlalchemy.url",
    settings.DATABASE_URL,
)


# ----------------------------------------------------------------------
# Offline migrations
# ----------------------------------------------------------------------

def run_migrations_offline() -> None:
    """
    Run migrations in offline mode.

    This generates SQL without creating a live database connection.
    Example:
        python -m alembic upgrade head --sql
    """

    url = settings.DATABASE_URL

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ----------------------------------------------------------------------
# Online migration callback
# ----------------------------------------------------------------------

def _do_run_migrations(connection: Connection) -> None:
    """
    Configure the Alembic migration context using a live connection.
    """

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


# ----------------------------------------------------------------------
# Online migrations
# ----------------------------------------------------------------------

async def run_migrations_online() -> None:
    """
    Run migrations in online mode using the async PostgreSQL engine.
    """

    connectable = async_engine_from_config(
        config.get_section(
            config.config_ini_section,
            {},
        ),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(_do_run_migrations)

    await connectable.dispose()


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------

if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())