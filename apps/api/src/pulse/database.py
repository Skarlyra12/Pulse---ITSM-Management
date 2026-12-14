"""Database engine and the declarative base shared by all domain modules.

Domain modules define their tables on ``Base``. Alembic compares migrations against
``Base.metadata``, so a model without a migration fails the ``alembic check`` gate.
"""

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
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
    return create_async_engine(str(settings.database_url), pool_pre_ping=True)
