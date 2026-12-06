"""Owner-scoped state repair. Never runs a graph, tool or business mutation."""
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from app.models import Approval, Conversation, SandboxWorkflow, SandboxExecutionJob, SandboxLead, SandboxOutbox, Task, ToolExecution
from app.services.sandbox_workflow_service import owned_workflow, verified_completed_result


def _flag_uncertain_records(db,task_id):
    db.query(ToolExecution).filter(ToolExecution.task_id==task_id,ToolExecution.status=='running').update(
        {'status':'interrupted','error_message':'Outcome requires manual review. No action was replayed.'},synchronize_session=False)


def _has_execution_evidence(db,workflow):
    return (db.query(ToolExecution.id).filter_by(task_id=workflow.task_id).first() is not None
            or db.query(SandboxLead.id).filter_by(workflow_id=workflow.id).first() is not None
            or db.query(SandboxOutbox.id).filter_by(workflow_id=workflow.id).first() is not None)


def settle_failure(db,job,code):
    """Caller holds the job lock. Preserve completed/uncertain business evidence."""
    workflow=db.query(SandboxWorkflow).filter_by(id=job.workflow_id,user_id=job.user_id).with_for_update().populate_existing().one_or_none()
    if workflow is None:return
    task=db.query(Task).join(Conversation,Conversation.id==Task.conversation_id).filter(Task.id==workflow.task_id,Conversation.user_id==job.user_id).with_for_update(of=Task).populate_existing().one_or_none()
    approval=db.get(Approval,workflow.approval_id)
    if task is None or approval is None:return
    if workflow.status=='cancelled':
        job.status='cancelled';task.status='cancelled'
    elif workflow.status=='completed' and verified_completed_result(db,workflow,approval,task):
        job.status='completed';job.error_code=None
    elif workflow.status=='completed' or _has_execution_evidence(db,workflow):
        _flag_uncertain_records(db,task.id)
        job.status='failed';job.error_code='outcome_unverified';workflow.status='review_required';task.status='review_required'
        task.result={**(task.result or {}),'execution_status':'review_required','execution':'outcome_unverified','error':'Business outcome requires manual review. No action was replayed.'}
    else:
        workflow.status='expired' if code=='approval_expired' else 'failed'
        task.status=workflow.status
        task.result={**(task.result or {}),'execution_status':task.status,'execution':'no_verified_outcome','error':'Sandbox execution stopped. Review the failure before creating a new proposal.','error_code':code}
    job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None


def reconcile_workflow(db,owner,workflow_id):
    """Explicit bounded repair; active leases and ambiguous outcomes fail closed."""
    try:
        owned_workflow(db,owner,workflow_id)
        job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id,user_id=owner).with_for_update(nowait=True).populate_existing().one_or_none()
        workflow=db.query(SandboxWorkflow).filter_by(id=workflow_id,user_id=owner).with_for_update(nowait=True).populate_existing().one()
        now=db.scalar(select(func.clock_timestamp()))
        if job is not None and job.status=='processing' and (job.lease_expires_at is None or job.lease_expires_at>now):
            raise HTTPException(409,'Execution is active or its lease is uncertain. No reconciliation performed.')
        task=db.query(Task).join(Conversation,Conversation.id==Task.conversation_id).filter(Task.id==workflow.task_id,Conversation.user_id==owner).with_for_update(of=Task,nowait=True).populate_existing().one_or_none()
        approval=db.query(Approval).filter_by(id=workflow.approval_id,task_id=workflow.task_id).with_for_update(nowait=True).populate_existing().one_or_none()
        if task is None or approval is None:raise HTTPException(409,'Workflow references require manual review.')
        verified=workflow.status=='completed' and verified_completed_result(db,workflow,approval,task)
        if verified:
            if job is not None:
                job.status='completed';job.error_code=None;job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None
            outcome='verified_completed'
        elif workflow.status=='completed' or (job is not None and job.status=='completed') or _has_execution_evidence(db,workflow):
            _flag_uncertain_records(db,task.id)
            workflow.status='review_required';task.status='review_required'
            task.result={**(task.result or {}),'execution_status':'review_required','execution':'outcome_unverified','error':'Persisted outcome requires manual review. No action was replayed.'}
            if job is not None:
                job.status='failed';job.error_code='outcome_unverified';job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None
            outcome='manual_review'
        elif job is not None and job.status=='failed':
            settle_failure(db,job,job.error_code or 'execution_failed');outcome='terminal_failure'
        elif approval.status=='pending' and (workflow.approval_expires_at is None or workflow.approval_expires_at<=now):
            approval.status='expired';workflow.status='expired';task.status='expired'
            if job is not None:
                job.status='cancelled';job.error_code='approval_expired';job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None
            outcome='expired'
        elif approval.status in {'rejected','cancelled','expired'} or workflow.status=='cancelled':
            terminal='cancelled' if workflow.status=='cancelled' else approval.status
            workflow.status=terminal;task.status=terminal
            if job is not None:
                job.status='cancelled';job.error_code='approval_'+terminal;job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None
            outcome=terminal
        elif workflow.status in {'failed','expired','rejected','review_required'}:
            outcome='manual_review'
        elif approval.status=='approved' and (workflow.approval_expires_at is None or workflow.approval_expires_at<=now):
            workflow.status='expired';task.status='expired'
            if job is not None:
                job.status='failed';job.error_code='approval_expired';job.lease_token=None;job.lease_expires_at=None;job.next_attempt_at=None
            outcome='expired'
        elif job is None and approval.status=='approved':
            # Recreating a missing job would silently re-authorize unknown work.
            workflow.status='review_required';task.status='review_required'
            task.result={**(task.result or {}),'execution_status':'review_required','execution':'outcome_unverified','error':'Approved workflow has no execution job. Manual review is required.'}
            outcome='manual_review'
        else:
            # Eligible queued or expired claims stay in the existing bounded worker path.
            outcome='unchanged'
        db.commit()
        return {'workflow_id':workflow_id,'status':workflow.status,'reconciliation':outcome,'replayed':False}
    except OperationalError as exc:
        db.rollback()
        if getattr(exc.orig,'sqlstate',None)=='55P03':
            raise HTTPException(409,'Workflow state is busy. No reconciliation performed.') from None
        raise HTTPException(503,'Workflow state could not be reconciled.') from None
    except SQLAlchemyError:
        db.rollback();raise HTTPException(503,'Workflow state could not be reconciled.') from None
    except Exception:
        db.rollback();raise
