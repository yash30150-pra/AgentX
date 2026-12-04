"""Durable, leased worker for sandbox-only execution jobs."""
import logging
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import SandboxExecutionJob
from app.services.sandbox_workflow_service import resume_workflow

logger=logging.getLogger(__name__)
MAX_ATTEMPTS=3
LEASE_SECONDS=120


def claim_job(db: Session, *, workflow_id=None):
    now=db.execute(select(func.clock_timestamp())).scalar_one()
    exhausted_query=db.query(SandboxExecutionJob).filter(SandboxExecutionJob.status=="processing",SandboxExecutionJob.lease_expires_at<=now,SandboxExecutionJob.attempts>=MAX_ATTEMPTS)
    if workflow_id is not None: exhausted_query=exhausted_query.filter_by(workflow_id=workflow_id)
    exhausted=exhausted_query.with_for_update(skip_locked=True).all()
    for item in exhausted:
        item.status="failed"; item.error_code="attempts_exhausted"; item.lease_token=None; item.lease_expires_at=None
    eligible=or_(and_(SandboxExecutionJob.status=="pending",or_(SandboxExecutionJob.next_attempt_at.is_(None),SandboxExecutionJob.next_attempt_at<=now)),and_(SandboxExecutionJob.status=="processing",SandboxExecutionJob.lease_expires_at<=now))
    query=db.query(SandboxExecutionJob).filter(eligible,SandboxExecutionJob.attempts<MAX_ATTEMPTS)
    if workflow_id is not None: query=query.filter_by(workflow_id=workflow_id)
    job=query.order_by(SandboxExecutionJob.created_at,SandboxExecutionJob.id).with_for_update(skip_locked=True).first()
    if job is None:
        db.commit(); return None
    token=uuid4(); job.status="processing"; job.attempts+=1; job.lease_token=token; job.lease_expires_at=now+timedelta(seconds=LEASE_SECONDS); job.error_code=None
    result=(job.id,job.workflow_id,job.user_id,token)
    db.commit(); return result


def run_one(factory, *, workflow_id=None) -> bool:
    with factory() as db:
        claim=claim_job(db,workflow_id=workflow_id)
    if claim is None: return False
    job_id,workflow_id,owner,token=claim
    try:
        with factory() as db:
            resume_workflow(db,owner,workflow_id,claim=(job_id,token))
    except Exception as exc:
        logger.warning("sandbox_job_execution_failed type=%s",type(exc).__name__)
        with factory() as db:
            job=db.query(SandboxExecutionJob).filter_by(id=job_id).with_for_update().one_or_none()
            if job is not None and job.status=="processing" and job.lease_token==token:
                now=db.execute(select(func.clock_timestamp())).scalar_one()
                permanent=isinstance(exc,HTTPException) and exc.status_code in {404,409}
                job.status="failed" if permanent or job.attempts>=MAX_ATTEMPTS else "pending"
                job.next_attempt_at=now+timedelta(seconds=5*job.attempts) if job.status=="pending" else None
                job.error_code="authorization_or_state_conflict" if permanent else "execution_failed"; job.lease_token=None; job.lease_expires_at=None
                db.commit()
    return True
