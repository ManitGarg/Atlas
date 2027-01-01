import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.db.base import Base
import app.models  # noqa: F401 - register all ORM models on Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    """Resolve database URL dynamically.

    If ALEMBIC_DATABASE_URL is explicitly supplied, use it directly without
    importing application Settings (avoiding requiring unrelated secrets such
    as SECRET_KEY for offline SQL generation or isolated CI/test migrations).
    Otherwise, load and validate Settings as usual.
    """
    override_url = os.environ.get("ALEMBIC_DATABASE_URL", "").strip()
    if override_url:
        if override_url.startswith("postgres://"):
            return "postgresql+psycopg2://" + override_url[len("postgres://"):]
        return override_url

    from app.core.config import settings

    return settings.DATABASE_URL


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode without creating a live DB engine."""
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode using a NullPool engine."""
    connectable = create_engine(
        get_database_url(),
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
