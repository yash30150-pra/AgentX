"""Observed database-session presence, not an assertion of worker responsiveness."""
from contextlib import contextmanager
from sqlalchemy import text

WORKER_LOCK=64381920471500


@contextmanager
def advertise_worker(engine):
    with engine.connect() as connection:
        connection.execute(text('SELECT pg_advisory_lock_shared(:key)'),{'key':WORKER_LOCK})
        connection.commit()
        try:yield
        finally:
            try:
                connection.execute(text('SELECT pg_advisory_unlock_shared(:key)'),{'key':WORKER_LOCK});connection.commit()
            except Exception:connection.invalidate()


def observed_worker_status(engine):
    try:
        with engine.connect() as connection:
            present=connection.scalar(text("""SELECT EXISTS (SELECT 1 FROM pg_locks
                WHERE locktype='advisory' AND mode='ShareLock' AND granted AND objsubid=1
                AND classid=CAST(:high AS oid) AND objid=CAST(:low AS oid)
                AND database=(SELECT oid FROM pg_database WHERE datname=current_database()))"""),
                {'high':WORKER_LOCK>>32,'low':WORKER_LOCK & 0xffffffff})
        return 'connection_observed' if present else 'not_observed'
    except Exception:
        return 'unknown'
