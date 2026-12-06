"""Bounded orphan cleanup for an explicitly guarded isolated database."""
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import text


def clean_isolated_orphans(engine, *, apply=False, minimum_age_hours=24, thread_ids=None):
    if minimum_age_hours < 24:
        raise ValueError('Checkpoint retention must be at least 24 hours')
    url = engine.url
    if (url.host, url.port, url.database, url.username) != ('127.0.0.1',5433,'agentx_test','agentx_test'):
        raise ValueError('Unexpected isolated database target')
    if thread_ids is not None:
        if not thread_ids or len(thread_ids)>100 or any(not isinstance(value,UUID) for value in thread_ids):
            raise ValueError('Select between one and 100 UUID threads')
    if apply and thread_ids is None:
        raise ValueError('Explicit reviewed thread UUIDs are required for checkpoint deletion')
    cutoff = datetime.now(timezone.utc) - timedelta(hours=minimum_age_hours)
    with engine.begin() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one()) != ('agentx_test','agentx_test'):
            raise ValueError('Unexpected connected database identity')
        # Fail quickly if a worker or creator holds a conflicting transaction.
        conn.execute(text("SET LOCAL lock_timeout='2s'"))
        conn.execute(text("SET LOCAL statement_timeout='10s'"))
        # Creators write checkpoints before inserting workflows. Lock checkpoint
        # tables first, then workflow rows, to serialize the absence check.
        conn.execute(text('LOCK TABLE agentx_checkpoints.checkpoints, agentx_checkpoints.checkpoint_blobs, agentx_checkpoints.checkpoint_writes IN SHARE ROW EXCLUSIVE MODE'))
        conn.execute(text('LOCK TABLE public.sandbox_workflows IN SHARE ROW EXCLUSIVE MODE'))
        scope = ' AND c.thread_id = ANY(:selected)' if thread_ids is not None else ''
        rows = conn.execute(text('''SELECT thread_id,array_agg(checkpoint->>'ts') AS times
            FROM agentx_checkpoints.checkpoints c
            WHERE NOT EXISTS (SELECT 1 FROM public.sandbox_workflows w WHERE w.id::text=c.thread_id)
            ''' + scope + ' GROUP BY thread_id ORDER BY thread_id LIMIT 100'),
            {'selected':[str(value) for value in thread_ids]} if thread_ids is not None else {}).all()
        candidates=[]
        for thread_id,times in rows:
            try:
                UUID(thread_id)
                dates=[datetime.fromisoformat(value.replace('Z','+00:00')) for value in times]
                if dates and all(value.tzinfo is not None and value < cutoff for value in dates):
                    candidates.append(thread_id)
            except (ValueError,TypeError,AttributeError):
                continue
        if apply:
            for table in ('checkpoint_writes','checkpoint_blobs','checkpoints'):
                conn.execute(text(f'DELETE FROM agentx_checkpoints.{table} WHERE thread_id = ANY(:ids)'), {'ids':candidates})
        return {'eligible_threads':len(candidates),'deleted_threads':len(candidates) if apply else 0}
