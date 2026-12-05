"""Owner-scoped progress and conservative reconciliation for synchronous chat."""
from contextlib import contextmanager
import hashlib
import logging
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text
from app.models import Conversation, Task

logger = logging.getLogger(__name__)
TRACKING = 'postgres_session_lock_v1'


def lock_key(task_id):
    return int.from_bytes(hashlib.sha256(('agentx-chat:'+str(task_id)).encode()).digest()[:8], 'big', signed=True)


def owned_task(db, owner, task_id, *, lock=False):
    query = db.query(Task).join(Conversation,Task.conversation_id==Conversation.id).filter(Task.id==task_id,Conversation.user_id==owner)
    if lock:
        query=query.with_for_update(of=Task).populate_existing()
    task=query.one_or_none()
    if task is None:
        raise HTTPException(404,'Task not found')
    return task


def persist_progress(db, task, result):
    if (task.result or {}).get('execution_tracking')==TRACKING:
        db.refresh(task,with_for_update=True)
        if task.status!='running':
            raise HTTPException(409,'Task execution has already stopped.')
    task.result=result
    db.commit()


@contextmanager
def execution_guard(db, task):
    # A dedicated checked-out connection retains its session lock through the
    # request, independently of the ORM commits used by tools and progress.
    with db.get_bind().connect() as connection:
        key=lock_key(task.id)
        connection.execute(text('SELECT pg_advisory_lock(:key)'),{'key':key})
        try:
            task.result={'execution_tracking':TRACKING,'execution_status':'planning','tools':[]}
            db.commit()
            yield
        except Exception:
            db.rollback()
            db.refresh(task)
            if task.status=='running':
                task.status='failed'
                task.result={**(task.result or {}),'execution_status':'failed','error':'Execution stopped unexpectedly. Review saved tool history before starting another task.'}
                db.commit()
            raise
        finally:
            try:
                connection.execute(text('SELECT pg_advisory_unlock(:key)'),{'key':key})
                connection.commit()
            except Exception:
                connection.invalidate()
                logger.warning('chat_execution_lock_release_failed')


def reconcile(db, owner: UUID, task_id: UUID):
    task=owned_task(db,owner,task_id)
    if task.status!='running':
        return task
    if (task.result or {}).get('execution_tracking')!=TRACKING:
        raise HTTPException(409,'Execution liveness is unknown. This task requires manual review.')
    with db.get_bind().connect() as connection:
        key=lock_key(task.id)
        acquired=connection.scalar(text('SELECT pg_try_advisory_lock(:key)'),{'key':key})
        if not acquired:
            raise HTTPException(409,'Task execution is still active.')
        try:
            task=owned_task(db,owner,task_id,lock=True)
            if task.status=='running':
                task.status='interrupted'
                task.result={**(task.result or {}),'execution_status':'interrupted','error':'Execution was interrupted. Saved tool results may be partial. No actions were replayed.'}
                db.commit()
            return task
        finally:
            connection.execute(text('SELECT pg_advisory_unlock(:key)'),{'key':key})
            connection.commit()
