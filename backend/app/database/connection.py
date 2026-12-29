"""
Vibely Backend - Database Connection

Async SQLAlchemy engine, session factory, and the `get_db` FastAPI
dependency. This module ONLY manages the database connection lifecycle —
no models, no table definitions, no queries, no business logic.

Usage:
    from app.database.connection import get_db

    @router.get("/example")
    async def example(db: AsyncSession = Depends(get_db)):
        ...
"""

import logging
from typing import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------
# DATABASE_URL is read from settings only — never hardcoded and never logged.
# Expected scheme: postgresql+asyncpg://user:password@host:port/dbname
engine: AsyncEngine = create_async_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,          # log SQL statements only in debug/dev mode
    pool_pre_ping=True,           # validate connections before use (avoids stale-connection errors)
    pool_size=5,                  # baseline number of persistent connections
    max_overflow=10,              # extra connections allowed under load
    pool_timeout=30,              # seconds to wait for a connection before raising
    pool_recycle=1800,            # recycle connections every 30 min (avoids DB-side idle timeouts)
)


# ---------------------------------------------------------------------------
# Session factory
# ---------------------------------------------------------------------------
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------
async def get_db() -> AsyncIterator[AsyncSession]:
    """
    Yields a request-scoped AsyncSession and guarantees cleanup.

    On success the session is simply closed (routes/services are
    responsible for committing their own unit of work). On error the
    session is rolled back before being closed and re-raised, so a failed
    request never leaves a dangling transaction.
    """
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            logger.error("Database session rolled back due to an unhandled error.")
            raise
        finally:
            await session.close()

# ---------------------------------------------------------------------------
# Connectivity check (for health/readiness endpoints)
# ---------------------------------------------------------------------------
async def check_database_connection() -> bool:
    """
    Lightweight connectivity probe. Returns True if the database is
    reachable, False otherwise. Never raises, and never logs connection
    details or credentials — only a generic status message.
    """
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.error("Database connectivity check failed.")
        return False


# ---------------------------------------------------------------------------
# Engine disposal (called from app lifespan on shutdown)
# ---------------------------------------------------------------------------
async def close_database_connection() -> None:
    """Disposes of the engine's connection pool on application shutdown."""
    await engine.dispose()
    logger.info("Database engine disposed.")