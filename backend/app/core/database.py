from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def normalize_database_url(url: str) -> str:
    """Use SQLAlchemy's Psycopg 3 dialect for standard PostgreSQL URLs."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


def database_connect_args(url: str, app_env: str) -> dict[str, str]:
    """Permit non-TLS only for the explicitly named disposable local test DB."""
    if app_env == "test":
        parsed = make_url(normalize_database_url(url))
        if (parsed.drivername != "postgresql+psycopg" or parsed.host != "127.0.0.1"
                or parsed.port != 5433 or parsed.database != "agentx_test" or parsed.username != "agentx_test"
                or parsed.query):
            raise ValueError("Test database target is not the approved isolated local database.")
        return {"sslmode": "disable"}
    return {"sslmode": "require"}


@lru_cache
def get_engine() -> Engine | None:
    database_url = get_settings().database_url
    if not database_url:
        return None
    return create_engine(
        normalize_database_url(database_url),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=1800,
        connect_args=database_connect_args(database_url, get_settings().app_env),
    )


def get_session_factory() -> sessionmaker[Session] | None:
    engine = get_engine()
    return sessionmaker(bind=engine, autoflush=False, autocommit=False) if engine else None


def get_db_session() -> Generator[Session, None, None]:
    factory = get_session_factory()
    if factory is None:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Database is not configured.")
    session = factory()
    try:
        yield session
    finally:
        session.close()


def check_database_connection() -> tuple[bool, str]:
    engine = get_engine()
    if engine is None:
        return False, "DATABASE_URL is not configured. Add your Supabase PostgreSQL connection string to backend/.env."
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True, "Database connection verified."
    except SQLAlchemyError:
        return False, "Database connection failed. Verify DATABASE_URL, network access, and Supabase credentials."
