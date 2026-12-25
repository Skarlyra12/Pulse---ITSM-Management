"""Database engine and the declarative base shared by all domain modules.

Domain modules define their tables on ``Base``. Alembic compares migrations against
``Base.metadata``, so a model without a migration fails the ``alembic check`` gate.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import Engine, MetaData
from sqlalchemy import create_engine as create_sync_engine_
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from pulse.config import Settings

# Deterministic constraint names keep migrations reviewable and reversible.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def create_engine(settings: Settings) -> AsyncEngine:
    """Create the API's async engine. Connections are opened lazily, on first use."""
    # Error texts are logged, and bound values can name cases and people: keep them out (TB-39).
    return create_async_engine(str(settings.database_url), pool_pre_ping=True, hide_parameters=True)


def create_sync_engine(settings: Settings) -> Engine:
    """Create a synchronous engine (worker processes, bulk loading). Same driver: psycopg 3."""
    # Parameters are hidden for the same reason as in create_engine.
    return create_sync_engine_(str(settings.database_url), pool_pre_ping=True, hide_parameters=True)


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request, closed afterwards."""
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session
