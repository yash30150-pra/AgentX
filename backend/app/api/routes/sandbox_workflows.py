from uuid import UUID
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.authentication import get_current_user
from app.core.config import get_settings
from app.core.database import get_db_session
from app.models import Approval, SandboxEmailDraft, SandboxExecutionJob, SandboxLead, SandboxOutbox, SandboxWorkflow, Task
from app.services.sandbox_workflow_service import cancel_missing_checkpoint, cancel_pending_workflow, checkpoint_presence, create_email_workflow, create_workflow, owned_workflow, resume_workflow, verified_completed_result
from app.services.sandbox_idempotency import prepare

router = APIRouter(prefix="/sandbox/workflows", tags=["sandbox workflows"])


class CreateRequest(BaseModel):
    objective: str = Field(min_length=1,max_length=2000)
    company: str = Field(min_length=1,max_length=200)
    planning_mode: Literal["fixture","gemini"] = "fixture"


class EmailDraftRequest(BaseModel):
    recipient: str = Field(min_length=3,max_length=320,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def enabled():
    if not get_settings().sandbox_workflows_enabled:
        raise HTTPException(503,"Sandbox workflows are not enabled.")


def displayed_status(workflow_status: str, approval_status: str, job_status: str | None) -> str:
    """Show durable execution state without changing the underlying records."""
    if workflow_status == 'completed':
        return 'completed'
    if workflow_status in {'failed','expired','rejected','cancelled','review_required'}:
        return workflow_status
    if job_status in {'failed', 'cancelled', 'processing'}:
        return job_status
    if approval_status == 'rejected':
        return 'rejected'
    if approval_status == 'approved' and job_status == 'pending':
        return 'queued'
    return workflow_status


def describe(db: Session, workflow: SandboxWorkflow):
    approval = db.get(Approval, workflow.approval_id)
    lead = db.query(SandboxLead).filter_by(workflow_id=workflow.id,user_id=workflow.user_id).one_or_none()
    job = db.query(SandboxExecutionJob).filter_by(workflow_id=workflow.id,user_id=workflow.user_id).one_or_none()
    draft = db.query(SandboxEmailDraft).filter_by(workflow_id=workflow.id,user_id=workflow.user_id).one_or_none()
    outbox = db.query(SandboxOutbox).filter_by(workflow_id=workflow.id,user_id=workflow.user_id).one_or_none()
    status=displayed_status(workflow.status,approval.status,job.status if job else None)
    if status == "completed" and not verified_completed_result(db,workflow,approval,db.get(Task,workflow.task_id)):
        status="outcome_unverified"
    return {"id":workflow.id,"mode":"SANDBOX","objective":workflow.objective,"status":status,
            "approval_id":workflow.approval_id,"approval_status":approval.status,"approval_expires_at":workflow.approval_expires_at,"action":approval.action_payload,"plan":workflow.plan,
            "job": {"status":job.status,"attempts":job.attempts,"error_code":job.error_code,
                    "next_attempt_at":job.next_attempt_at,"lease_expires_at":job.lease_expires_at,"max_attempts":3} if job else None,
            "draft": {"id":draft.id,"recipient":draft.recipient,"subject":draft.subject,"body":draft.body} if draft else None,
            "outbox": {"id":outbox.id,"recipient":outbox.recipient,"subject":outbox.subject,"body":outbox.body} if outbox else None,
            "lead": {"id":lead.id,"company":lead.company,"notes":lead.notes} if lead else None}


@router.post("",status_code=201,dependencies=[Depends(enabled)])
def create(data: CreateRequest, db: Session = Depends(get_db_session), user=Depends(get_current_user), idempotency_key: UUID | None = Header(default=None, alias='Idempotency-Key')):
    if not data.objective.strip() or not data.company.strip(): raise HTTPException(422,"Objective and company are required.")
    payload={'objective':data.objective.strip(),'company':data.company.strip(),'planning_mode':data.planning_mode}
    existing,digest=prepare(db,user.id,idempotency_key,'sales',payload)
    item=existing or create_workflow(db,user.id,payload['objective'],payload['company'],planning_mode=data.planning_mode,idempotency_key=idempotency_key,request_hash=digest)
    return describe(db,item)


@router.post("/{workflow_id}/email-draft",status_code=201,dependencies=[Depends(enabled)])
def draft_email(workflow_id: UUID,data: EmailDraftRequest,db: Session = Depends(get_db_session),user=Depends(get_current_user),idempotency_key: UUID | None = Header(default=None, alias='Idempotency-Key')):
    existing,digest=prepare(db,user.id,idempotency_key,'email',{'workflow_id':str(workflow_id),'recipient':data.recipient})
    return describe(db,existing or create_email_workflow(db,user.id,workflow_id,data.recipient,idempotency_key=idempotency_key,request_hash=digest))


@router.get("",dependencies=[Depends(enabled)])
def listing(db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    items = db.query(SandboxWorkflow).filter_by(user_id=user.id).order_by(SandboxWorkflow.created_at.desc()).limit(50).all()
    return [describe(db,item) for item in items]


@router.get("/{workflow_id}",dependencies=[Depends(enabled)])
def detail(workflow_id: UUID, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    return describe(db,owned_workflow(db,user.id,workflow_id))


@router.post("/{workflow_id}/resume",dependencies=[Depends(enabled)])
def resume(workflow_id: UUID, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    return describe(db,resume_workflow(db,user.id,workflow_id))


@router.post("/{workflow_id}/cancel",dependencies=[Depends(enabled)])
def cancel(workflow_id: UUID, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    return describe(db,cancel_pending_workflow(db,user.id,workflow_id))


@router.get("/{workflow_id}/checkpoint-status",dependencies=[Depends(enabled)])
def checkpoint_status(workflow_id: UUID, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    return {"workflow_id":workflow_id,"checkpoint_status":checkpoint_presence(db,user.id,workflow_id)}


@router.post("/{workflow_id}/cancel-missing-checkpoint",dependencies=[Depends(enabled)])
def cancel_missing(workflow_id: UUID, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    return describe(db,cancel_missing_checkpoint(db,user.id,workflow_id))


@router.post('/{workflow_id}/reconcile',dependencies=[Depends(enabled)])
def reconcile(workflow_id:UUID,db:Session=Depends(get_db_session),user=Depends(get_current_user)):
    from app.services.sandbox_reconciliation_service import reconcile_workflow
    return reconcile_workflow(db,user.id,workflow_id)
