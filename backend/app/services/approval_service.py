from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from datetime import datetime, timezone
from app.models import Approval, Task, Conversation
def create(db: Session, task_id, action_type, payload):
    item=Approval(task_id=task_id,action_type=action_type,action_payload=payload,status="pending"); db.add(item); db.commit(); db.refresh(item); return item
def decide(db: Session, approval_id, approved: bool, actor, reason: str | None = None, decision_key=None):
    """Lock an owner-scoped approval and update its task atomically."""
    try:
        item = (db.query(Approval)
            .join(Task, Approval.task_id == Task.id)
            .join(Conversation, Task.conversation_id == Conversation.id)
            .filter(Approval.id == approval_id, Conversation.user_id == actor)
            .populate_existing()
            .with_for_update(of=(Approval, Task, Conversation))
            .one_or_none())
        if item is None:
            raise HTTPException(404, "Approval not found")
        if item.status != "pending":
            expected = "approved" if approved else "rejected"
            if (decision_key is not None and item.decision_key == decision_key and item.status == expected
                    and item.approved_by == str(actor) and item.rejection_reason == (None if approved else reason)):
                return item
            raise HTTPException(status.HTTP_409_CONFLICT, "Approval has already been decided")
        task = db.get(Task, item.task_id)
        if task is None:
            raise HTTPException(404, "Approval not found")
        if approved and item.action_type in {"sandbox_create_crm_lead", "sandbox_send_email", "sandbox_escalate_ticket", "sandbox_resolve_ticket", "sandbox_update_crm_lead"}:
            from app.models import SandboxExecutionJob, SandboxWorkflow
            from app.services.sandbox_workflow_service import action_digest
            workflow = db.query(SandboxWorkflow).filter_by(approval_id=item.id, task_id=task.id, user_id=actor).one_or_none()
            if workflow is None or workflow.status != "awaiting_approval" or action_digest(item.action_payload) != workflow.action_hash:
                raise HTTPException(409, "Sandbox action does not match its original proposal")
            if workflow.approval_expires_at is None or workflow.approval_expires_at <= datetime.now(timezone.utc):
                item.status="expired"; task.status="expired"; workflow.status="expired"
                db.commit()
                raise HTTPException(409, "Sandbox approval has expired")
            db.add(SandboxExecutionJob(user_id=actor, workflow_id=workflow.id, status="pending"))
        item.status = "approved" if approved else "rejected"
        item.decision_key = decision_key
        item.approved_by = str(actor)
        item.rejection_reason = None if approved else reason
        if approved:
            # Approval authorizes a proposal; it is not evidence that an
            # executor has run or that any external action succeeded.
            task.status = "awaiting_execution"
            task.result = {"approved_action": item.action_type, "execution": "not_executed"}
        else:
            task.status = "rejected"
            from app.models import SandboxWorkflow
            workflow=db.query(SandboxWorkflow).filter_by(approval_id=item.id,task_id=task.id,user_id=actor).one_or_none()
            if workflow is not None and workflow.status=='awaiting_approval':workflow.status='rejected'
        db.commit()
        return item
    except Exception:
        db.rollback()
        raise
