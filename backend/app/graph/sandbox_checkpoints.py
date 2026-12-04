"""Explicit PostgreSQL checkpoint connections; no automatic schema changes."""
from contextlib import contextmanager
import psycopg
from sqlalchemy import text
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from app.core.config import get_settings
from app.core.database import database_connect_args, normalize_database_url


@contextmanager
def creation_checkpoint_saver(db):
    """Write initial graph state inside the transaction that creates its workflow."""
    connection = db.connection()
    previous = connection.scalar(text("SELECT current_setting('search_path')"))
    connection.execute(text("SET LOCAL search_path TO agentx_checkpoints"))
    driver = connection.connection.driver_connection
    # PostgresSaver obtains its own dict-row cursors. The caller owns the
    # transaction and rolls it back if graph invocation or persistence fails.
    yield PostgresSaver(driver, serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
    connection.execute(text("SELECT set_config('search_path', :path, true)"), {"path":previous})


@contextmanager
def checkpoint_saver():
    settings=get_settings()
    if not settings.database_url: raise RuntimeError("Database configuration is unavailable")
    args=database_connect_args(settings.database_url,settings.app_env)
    uri=make_url(normalize_database_url(settings.database_url)).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(uri,autocommit=True,row_factory=dict_row,options="-c search_path=agentx_checkpoints",**args) as conn:
        yield PostgresSaver(conn,serde=JsonPlusSerializer(allowed_msgpack_modules=[]))
