"""Alembic migration environment.

The connection URL comes from (in order of precedence):

1. ``config.attributes["database_url"]``, which tests set programmatically;
2. the validated ``PULSE_DATABASE_URL`` setting.
"""

from alembic import context
from sqlalchemy import create_engine, pool

from pulse.config import get_settings
from pulse.database import Base
from pulse.modules import load_all_models
from pulse.observability import configure_logging

config = context.config
load_all_models()  # every module's tables, so autogenerate and `alembic check` see them
target_metadata = Base.metadata


def _database_url() -> str:
    explicit = config.attributes.get("database_url")
    if isinstance(explicit, str):
        return explicit
    settings = get_settings()
    configure_logging(level=settings.log_level, log_format=settings.log_format)
    return str(settings.database_url)


def run_migrations_offline() -> None:
    """Emit SQL to stdout instead of executing it (``alembic upgrade head --sql``)."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
