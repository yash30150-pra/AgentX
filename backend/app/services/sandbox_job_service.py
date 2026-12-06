"""Durable, leased worker for sandbox-only execution jobs."""
import logging
from datetime import timedelta
from uuid import UUID,uuid4
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.models import SandboxExecutionJob,SandboxWorkflow,Approval
from app.services.sandbox_workflow_service import resume_workflow

logger=logging.getLogger(__name__)
MAX_ATTEMPTS=3
LEASE_SECONDS=120

FAILURE_REASONS={
    'Sandbox approval has expired or has no expiration.':'approval_expired',
    'Sandbox approval has expired.':'approval_expired',
    'Workflow requires approval from its owner.':'approval_required',
    'Approved action does not match the original proposal.':'action_mismatch',
    'Sandbox action no longer matches the approved record.':'record_version_conflict',
    'Sandbox execution lease is no longer valid.':'lease_invalid',
    'Sandbox execution lease expired.':'lease_expired',
    'Workflow checkpoint cannot be resumed.':'checkpoint_unavailable',
    'Sandbox workflow was cancelled.':'workflow_cancelled',
    'A sandbox lead for this company already exists.':'duplicate_lead',
}


def failure_details(error):
    status=error.status_code if isinstance(error,HTTPException) else None
    retryable=status in {408,425,429,500,502,503,504} if status is not None else True
    detail=error.detail if isinstance(error,HTTPException) else None
    category=FAILURE_REASONS.get(detail) if isinstance(detail,str) else None
    return status,category or ('execution_failed' if retryable else 'authorization_or_state_conflict'),retryable


def claim_job(db: Session, *, workflow_id=None):
    now=db.execute(select(func.clock_timestamp())).scalar_one()
    exhausted_query=db.query(SandboxExecutionJob).filter(SandboxExecutionJob.status=="processing",SandboxExecutionJob.lease_expires_at<=now,SandboxExecutionJob.attempts>=MAX_ATTEMPTS)
    if workflow_id is not None: exhausted_query=exhausted_query.filter_by(workflow_id=workflow_id)
    exhausted=exhausted_query.order_by(SandboxExecutionJob.id).limit(100).with_for_update(skip_locked=True).all()
    for item in exhausted:
        item.status="failed"; item.error_code="attempts_exhausted"; item.lease_token=None; item.lease_expires_at=None
        from app.services.sandbox_reconciliation_service import settle_failure
        settle_failure(db,item,'attempts_exhausted')
    eligible=or_(and_(SandboxExecutionJob.status=="pending",or_(SandboxExecutionJob.next_attempt_at.is_(None),SandboxExecutionJob.next_attempt_at<=now)),and_(SandboxExecutionJob.status=="processing",SandboxExecutionJob.lease_expires_at<=now))
    query=db.query(SandboxExecutionJob).filter(eligible,SandboxExecutionJob.attempts<MAX_ATTEMPTS)
    if workflow_id is not None: query=query.filter_by(workflow_id=workflow_id)
    job=query.order_by(SandboxExecutionJob.created_at,SandboxExecutionJob.id).with_for_update(skip_locked=True).first()
    if job is None:
        db.commit(); return None
    token=uuid4(); job.status="processing"; job.attempts+=1; job.lease_token=token; job.lease_expires_at=now+timedelta(seconds=LEASE_SECONDS); job.error_code=None
    result=(job.id,job.workflow_id,job.user_id,token)
    db.commit(); return result


def record_claim_failure(db,job_id,token,error):
    """One fenced failure transition, shared by worker and explicit resume."""
    _,category,retryable=failure_details(error)
    db.rollback()
    job=db.query(SandboxExecutionJob).filter_by(id=job_id).with_for_update().populate_existing().one_or_none()
    if job is not None and job.status=='processing' and job.lease_token==token:
        now=db.scalar(select(func.clock_timestamp()))
        job.status='failed' if not retryable or job.attempts>=MAX_ATTEMPTS else 'pending'
        job.next_attempt_at=now+timedelta(seconds=5*job.attempts) if job.status=='pending' else None
        job.error_code=category;job.lease_token=None;job.lease_expires_at=None
        if job.status=='failed':
            from app.services.sandbox_reconciliation_service import settle_failure
            settle_failure(db,job,category)
        db.commit()


def run_one(factory, *, workflow_id=None) -> bool:
    with factory() as db:
        claim=claim_job(db,workflow_id=workflow_id)
    if claim is None: return False
    job_id,workflow_id,owner,token=claim
    operation_id='unknown';attempt=0
    try:
        with factory() as db:
            diagnostic=(db.query(SandboxExecutionJob.attempts,Approval.action_payload['operation_id'].astext)
                        .join(SandboxWorkflow,SandboxWorkflow.id==SandboxExecutionJob.workflow_id)
                        .join(Approval,Approval.id==SandboxWorkflow.approval_id)
                        .filter(SandboxExecutionJob.id==job_id).one_or_none())
            if diagnostic:
                attempt=diagnostic[0]
                try:operation_id=str(UUID(diagnostic[1]))
                except (ValueError,TypeError,AttributeError):pass
            resume_workflow(db,owner,workflow_id,claim=(job_id,token))
    except Exception as exc:
        status,category,retryable=failure_details(exc)
        logger.warning('sandbox_job_execution_failed job_id=%s workflow_id=%s operation_id=%s attempt=%s max_attempts=%s http_status=%s category=%s retryable=%s type=%s',job_id,workflow_id,operation_id,attempt,MAX_ATTEMPTS,status,category,retryable,type(exc).__name__)
        with factory() as db:
            record_claim_failure(db,job_id,token,exc)
    return True
