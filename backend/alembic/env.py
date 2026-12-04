from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.core.database import database_connect_args, normalize_database_url
from app.models import Base

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is required for Alembic migrations.")
    context.configure(url=normalize_database_url(url), target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    url = get_settings().database_url
    if not url:
        raise RuntimeError("DATABASE_URL is required for Alembic migrations.")
    # Migrations must never share FastAPI's long-lived application pool. NullPool
    # opens at most one short-lived Psycopg connection for this command.
    connectable = create_engine(
        normalize_database_url(url),
        poolclass=pool.NullPool,
        connect_args=database_connect_args(url, get_settings().app_env),
    )
    try:
        with connectable.connect() as connection:
            context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
            with context.begin_transaction():
                context.run_migrations()
    except SQLAlchemyError as exc:
        raise RuntimeError(
            "Alembic could not establish its dedicated migration connection. "
            "Check Supabase session-pool capacity, DATABASE_URL, and network access."
        ) from exc
    finally:
        # NullPool closes each checked-out connection; dispose also releases any
        # dialect resources immediately when the Alembic command exits.
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
