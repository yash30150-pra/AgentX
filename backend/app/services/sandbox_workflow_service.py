"""Transactional sandbox-only CRM approval and execution."""
import hashlib
import json
import logging
from datetime import datetime, timedelta, timezone
from time import perf_counter
from uuid import UUID, uuid4
from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, select
from langgraph.types import Command
from app.graph.sandbox_sales import build_email_graph, build_graph, build_lead_update_graph, build_support_graph, build_support_resolution_graph
from app.graph.sandbox_checkpoints import checkpoint_saver, creation_checkpoint_saver
from app.models import Approval, Conversation, SandboxEmailDraft, SandboxExecutionJob, SandboxLead, SandboxOutbox, SandboxTicket, SandboxWorkflow, Task, ToolExecution
from app.tools.sandbox_registry import CREATE_LEAD, ESCALATE_TICKET, RESOLVE_TICKET, SEND_EMAIL, UPDATE_LEAD, DuplicateSandboxLeadError, SendEmailInput, execute_tool
from app.agents.sandbox_planning import SandboxPlanningError, propose_sandbox_sales_plan

logger = logging.getLogger(__name__)


def action_digest(action: dict) -> str:
    return hashlib.sha256(json.dumps(action, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def verified_completed_result(db: Session, workflow: SandboxWorkflow, approval: Approval, task: Task) -> bool:
    """Verify persisted business evidence without trusting checkpoint state.

    Updates may have been followed by later approved updates, so their current
    values need not equal a historical result. This checks that the owner-scoped
    target and the single matching durable execution record still exist.
    """
    if task is None or task.status != "completed" or approval.status != "approved" or approval.approved_by != str(workflow.user_id):
        return False
    action=approval.action_payload
    if not isinstance(action,dict) or action.get("mode") != "SANDBOX" or action_digest(action) != workflow.action_hash:
        return False
    records=(db.query(ToolExecution).filter_by(task_id=task.id,tool_name=approval.action_type,status="success").limit(2).all())
    if len(records)!=1 or records[0].input_data != action or not isinstance(records[0].output_data,dict):
        return False
    result=records[0].output_data
    if result != task.result or result.get("mode") != "SANDBOX" or result.get("verified") is not True:
        return False
    try:
        if approval.action_type == CREATE_LEAD.name:
            lead=db.query(SandboxLead).filter_by(id=UUID(result["lead_id"]),user_id=workflow.user_id,workflow_id=workflow.id).one_or_none()
            return lead is not None and lead.company == result.get("company") == action.get("company")
        if approval.action_type == UPDATE_LEAD.name:
            return result["lead_id"] == action["lead_id"] and db.query(SandboxLead.id).filter_by(id=UUID(result["lead_id"]),user_id=workflow.user_id).one_or_none() is not None
        if approval.action_type == SEND_EMAIL.name:
            entry=db.query(SandboxOutbox).filter_by(id=UUID(result["outbox_id"]),user_id=workflow.user_id,workflow_id=workflow.id).one_or_none()
            return entry is not None and str(entry.draft_id)==action["draft_id"] and (entry.recipient,entry.subject,entry.body)==(action["recipient"],action["subject"],action["body"])
        if approval.action_type in {ESCALATE_TICKET.name,RESOLVE_TICKET.name}:
            return result["ticket_id"] == action["ticket_id"] and result.get("status") == action["status"] and db.query(SandboxTicket.id).filter_by(id=UUID(result["ticket_id"]),user_id=workflow.user_id).one_or_none() is not None
    except (KeyError,TypeError,ValueError):
        return False
    return False


def create_workflow(db: Session, owner: UUID, objective: str, company: str, *, planning_mode: str = "fixture", idempotency_key: UUID | None = None, request_hash: str | None = None) -> SandboxWorkflow:
    if planning_mode not in {"fixture","gemini"}:
        raise HTTPException(422,"Unsupported planning mode.")
    proposal=None
    if planning_mode == "gemini":
        try:
            proposal=propose_sandbox_sales_plan(objective)
        except SandboxPlanningError as exc:
            code=422 if exc.code == "unsupported_intent" else 503 if exc.code == "provider_unavailable" else 502
            raise HTTPException(code,"The requested plan could not be safely prepared.") from None
    workflow_id=uuid4()
    operation_id = str(uuid4())
    action = {"operation_id":operation_id,"company":company,"notes":objective,"mode":"SANDBOX"}
    try:
        with creation_checkpoint_saver(db) as saver:
            graph=build_graph(saver)
            config={"configurable":{"thread_id":str(workflow_id)},"recursion_limit":8}
            graph_input={"objective":objective,"company":company}
            if proposal is not None: graph_input["planning_proposal"]=proposal
            state=graph.invoke(graph_input,config)
            if not state.get("__interrupt__"): raise RuntimeError("Workflow did not pause")
        conversation = Conversation(user_id=owner, title=objective[:250], status="open")
        db.add(conversation); db.flush()
        task = Task(conversation_id=conversation.id, title="Sandbox sales workflow", description=objective, status="awaiting_approval", priority="normal")
        db.add(task); db.flush()
        approval = Approval(task_id=task.id, action_type="sandbox_create_crm_lead", action_payload=action, status="pending")
        db.add(approval); db.flush()
        workflow = SandboxWorkflow(id=workflow_id,user_id=owner, task_id=task.id, approval_id=approval.id, objective=objective, status="awaiting_approval", plan=state["plan"], action_hash=action_digest(action),approval_expires_at=datetime.now(timezone.utc)+timedelta(hours=24))
        workflow.idempotency_key=idempotency_key; workflow.request_hash=request_hash
        db.add(workflow); db.commit(); db.refresh(workflow)
        return workflow
    except HTTPException:
        db.rollback(); raise
    except Exception as exc:
        db.rollback()
        logger.error("sandbox_workflow_create_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox workflow could not be created.") from None


def owned_workflow(db: Session, owner: UUID, workflow_id: UUID, *, lock: bool = False) -> SandboxWorkflow:
    query = db.query(SandboxWorkflow).filter_by(id=workflow_id, user_id=owner)
    if lock: query = query.with_for_update().populate_existing()
    item = query.one_or_none()
    if item is None: raise HTTPException(404, "Workflow not found")
    return item


def checkpoint_presence(db: Session, owner: UUID, workflow_id: UUID) -> str:
    """Return only checkpoint presence after application-level ownership checks.

    A storage error is not evidence that a checkpoint is absent. Checkpoint
    contents are deliberately not returned or used to authorize a mutation.
    """
    owned_workflow(db,owner,workflow_id)
    try:
        with checkpoint_saver() as saver:
            item=saver.get_tuple({"configurable":{"thread_id":str(workflow_id)}})
        return "present" if item is not None else "missing"
    except Exception as exc:
        logger.warning("sandbox_checkpoint_inspection_failed type=%s",type(exc).__name__)
        raise HTTPException(503,"Checkpoint status is unavailable.") from None


def cancel_missing_checkpoint(db: Session, owner: UUID, workflow_id: UUID) -> SandboxWorkflow:
    """Cancel a narrow legacy case only after confirming missing state.

    The job lock serializes against execution. Existing workflow or business
    evidence is never deleted. Updates to existing records require manual
    review because their absence of side effects cannot be independently
    inferred from the current record alone.
    """
    try:
        initial=owned_workflow(db,owner,workflow_id)
        prior=db.get(Approval,initial.approval_id)
        if prior is None or prior.status != "approved":
            raise HTTPException(409,"Only an approved workflow can use this recovery action.")
        job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id,user_id=owner).with_for_update().one_or_none()
        workflow=owned_workflow(db,owner,workflow_id,lock=True)
        approval=db.query(Approval).filter_by(id=workflow.approval_id,task_id=workflow.task_id).with_for_update().populate_existing().one_or_none()
        task=db.get(Task,workflow.task_id)
        if approval is None or approval.status != "approved" or approval.approved_by != str(owner):
            raise HTTPException(409,"Workflow approval is no longer valid.")
        unfinished=workflow.status=='awaiting_approval' and task is not None and task.status=='awaiting_execution'
        failed_missing=(workflow.status=='failed' and task is not None and task.status=='failed' and job is not None
                        and job.status=='failed' and job.error_code=='checkpoint_unavailable')
        if not (unfinished or failed_missing):
            raise HTTPException(409,"Workflow requires manual review.")
        if job is not None and job.status not in {"pending","processing","failed"}:
            raise HTTPException(409,"Workflow requires manual review.")
        if approval.action_type not in {CREATE_LEAD.name,SEND_EMAIL.name}:
            raise HTTPException(409,"This action requires manual review.")
        if db.query(ToolExecution.id).filter_by(task_id=task.id).first() is not None:
            raise HTTPException(409,"Execution evidence exists; manual review is required.")
        if (db.query(SandboxLead.id).filter_by(workflow_id=workflow.id).first() is not None
                or db.query(SandboxOutbox.id).filter_by(workflow_id=workflow.id).first() is not None):
            raise HTTPException(409,"Business evidence exists; manual review is required.")
        if checkpoint_presence(db,owner,workflow_id) != "missing":
            raise HTTPException(409,"Checkpoint is present; use the standard recovery controls.")
        if job is not None:
            job.status="cancelled"; job.lease_token=None; job.lease_expires_at=None; job.error_code="missing_checkpoint_cancelled"
        workflow.status="cancelled"; task.status="cancelled"
        db.commit(); db.refresh(workflow); return workflow
    except HTTPException:
        db.rollback(); raise
    except Exception as exc:
        db.rollback(); logger.error("sandbox_missing_checkpoint_cancel_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Workflow recovery could not be completed.") from None


def create_email_workflow(db: Session, owner: UUID, source_id: UUID, recipient: str, *, idempotency_key: UUID | None = None, request_hash: str | None = None, proposal_context: dict | None = None) -> SandboxWorkflow:
    """Prepare an immutable sandbox draft and its own approval checkpoint."""
    source=owned_workflow(db,owner,source_id)
    lead=db.query(SandboxLead).filter_by(workflow_id=source.id,user_id=owner).one_or_none()
    if source.status != "completed" or lead is None: raise HTTPException(409,"A completed sandbox lead is required.")
    workflow_id,draft_id,operation_id=uuid4(),uuid4(),uuid4()
    company=" ".join(lead.company.split())[:180]
    subject=f"A conversation with {company}"
    body=f"Hello {company} team,\n\nI would welcome a conversation about your business priorities.\n\nBest regards"
    action={"operation_id":str(operation_id),"draft_id":str(draft_id),"recipient":recipient,"subject":subject,"body":body,"mode":"SANDBOX"}
    SendEmailInput.model_validate(action)
    try:
        with creation_checkpoint_saver(db) as saver:
            graph=build_email_graph(saver); config={"configurable":{"thread_id":str(workflow_id)},"recursion_limit":8}
            state=graph.invoke({"objective":"Prepare a sandbox outreach email","company":company},config)
            if not state.get("__interrupt__"): raise RuntimeError("Workflow did not pause")
        conversation=Conversation(user_id=owner,title="Sandbox outreach draft",status="open"); db.add(conversation); db.flush()
        task=Task(conversation_id=conversation.id,title="Sandbox email workflow",description="Prepare a sandbox outreach email",status="awaiting_approval",priority="normal"); db.add(task); db.flush()
        approval=Approval(task_id=task.id,action_type=SEND_EMAIL.name,action_payload=action,status="pending"); db.add(approval); db.flush()
        workflow=SandboxWorkflow(id=workflow_id,user_id=owner,task_id=task.id,approval_id=approval.id,objective="Prepare a sandbox outreach email",status="awaiting_approval",plan=[{**state["plan"][0],"proposal_context":proposal_context},*state["plan"][1:]] if proposal_context else state["plan"],action_hash=action_digest(action),approval_expires_at=datetime.now(timezone.utc)+timedelta(hours=24))
        workflow.idempotency_key=idempotency_key; workflow.request_hash=request_hash
        db.add(workflow); db.flush()
        db.add(SandboxEmailDraft(id=draft_id,user_id=owner,workflow_id=workflow_id,lead_id=lead.id,recipient=recipient,subject=subject,body=body))
        db.commit(); db.refresh(workflow); return workflow
    except Exception as exc:
        db.rollback(); logger.error("sandbox_email_create_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox email draft could not be created.") from None


def create_support_workflow(db: Session, owner: UUID, ticket_id: UUID, *, resolution: str | None = None, idempotency_key: UUID | None = None, request_hash: str | None = None, proposal_context: dict | None = None) -> SandboxWorkflow:
    ticket=db.query(SandboxTicket).filter_by(id=ticket_id,user_id=owner).one_or_none()
    if ticket is None: raise HTTPException(404,"Sandbox ticket not found")
    if ticket.status not in ({"open","escalated"} if resolution is not None else {"open"}): raise HTTPException(409,"Ticket cannot be updated.")
    workflow_id=uuid4()
    response=resolution if resolution is not None else "Thank you for reporting this issue. It requires review by a support specialist."
    spec=RESOLVE_TICKET if resolution is not None else ESCALATE_TICKET
    target_status="resolved" if resolution is not None else "escalated"
    objective="Prepare a human-provided sandbox ticket resolution" if resolution is not None else "Review and escalate a sandbox support ticket"
    action={"operation_id":str(uuid4()),"ticket_id":str(ticket.id),"expected_updated_at":ticket.updated_at.isoformat(),"expected_status":ticket.status,"response":response,"status":target_status,"mode":"SANDBOX"}
    try:
        with creation_checkpoint_saver(db) as saver:
            graph=(build_support_resolution_graph if resolution is not None else build_support_graph)(saver); config={"configurable":{"thread_id":str(workflow_id)},"recursion_limit":8}
            state=graph.invoke({"objective":objective,"company":""},config)
            if not state.get("__interrupt__"): raise RuntimeError("Workflow did not pause")
        conversation=Conversation(user_id=owner,title="Sandbox support resolution" if resolution is not None else "Sandbox support escalation",status="open"); db.add(conversation); db.flush()
        task=Task(conversation_id=conversation.id,title="Sandbox support workflow",description=objective,status="awaiting_approval",priority="normal"); db.add(task); db.flush()
        approval=Approval(task_id=task.id,action_type=spec.name,action_payload=action,status="pending"); db.add(approval); db.flush()
        workflow=SandboxWorkflow(id=workflow_id,user_id=owner,task_id=task.id,approval_id=approval.id,objective=objective,status="awaiting_approval",plan=[{**state["plan"][0],"proposal_context":proposal_context},*state["plan"][1:]] if proposal_context else state["plan"],action_hash=action_digest(action),approval_expires_at=datetime.now(timezone.utc)+timedelta(hours=24))
        workflow.idempotency_key=idempotency_key; workflow.request_hash=request_hash
        db.add(workflow); db.commit(); db.refresh(workflow); return workflow
    except Exception as exc:
        db.rollback(); logger.error("sandbox_support_create_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox support workflow could not be created.") from None


def create_lead_update_workflow(db: Session, owner: UUID, lead_id: UUID, notes: str, *, idempotency_key: UUID | None = None, request_hash: str | None = None, proposal_context: dict | None = None) -> SandboxWorkflow:
    lead=db.query(SandboxLead).filter_by(id=lead_id,user_id=owner).one_or_none()
    if lead is None: raise HTTPException(404,"Sandbox lead not found")
    workflow_id=uuid4()
    action={"operation_id":str(uuid4()),"lead_id":str(lead.id),"expected_updated_at":lead.updated_at.isoformat(),"notes":notes,"mode":"SANDBOX"}
    try:
        with creation_checkpoint_saver(db) as saver:
            graph=build_lead_update_graph(saver); config={"configurable":{"thread_id":str(workflow_id)},"recursion_limit":8}
            state=graph.invoke({"objective":"Update sandbox CRM notes","company":""},config)
            if not state.get("__interrupt__"): raise RuntimeError("Workflow did not pause")
        conversation=Conversation(user_id=owner,title="Sandbox CRM update",status="open"); db.add(conversation); db.flush()
        task=Task(conversation_id=conversation.id,title="Sandbox CRM update",description="Update sandbox CRM notes",status="awaiting_approval",priority="normal"); db.add(task); db.flush()
        approval=Approval(task_id=task.id,action_type=UPDATE_LEAD.name,action_payload=action,status="pending"); db.add(approval); db.flush()
        workflow=SandboxWorkflow(id=workflow_id,user_id=owner,task_id=task.id,approval_id=approval.id,objective="Update sandbox CRM notes",status="awaiting_approval",plan=[{**state["plan"][0],"proposal_context":proposal_context},*state["plan"][1:]] if proposal_context else state["plan"],action_hash=action_digest(action),approval_expires_at=datetime.now(timezone.utc)+timedelta(hours=24))
        workflow.idempotency_key=idempotency_key; workflow.request_hash=request_hash
        db.add(workflow); db.commit(); db.refresh(workflow); return workflow
    except Exception as exc:
        db.rollback(); logger.error("sandbox_lead_update_create_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox CRM update could not be prepared.") from None


def cancel_pending_workflow(db: Session, owner: UUID, workflow_id: UUID) -> SandboxWorkflow:
    """Cancel before the business transaction holds the execution lock.

    Pending approvals lock in approval-first order. Once approved, cancellation
    uses the same job-first order as the worker. If execution holds that lock,
    cancellation waits and reports the committed result rather than undoing it.
    """
    try:
        workflow=owned_workflow(db,owner,workflow_id)
        initial_approval=db.get(Approval,workflow.approval_id)
        if initial_approval is not None and initial_approval.status == "approved":
            job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id,user_id=owner).with_for_update().one_or_none()
            workflow=owned_workflow(db,owner,workflow_id,lock=True)
            approval=db.query(Approval).filter_by(id=workflow.approval_id,task_id=workflow.task_id).with_for_update().populate_existing().one()
            if workflow.status == "completed" or (job is not None and job.status == "completed"):
                raise HTTPException(409,"The sandbox action has already completed.")
            if approval.status != "approved" or job is None or job.status not in {"pending","processing"}:
                raise HTTPException(409,"Workflow cannot be cancelled.")
            job.status="cancelled"; job.lease_token=None; job.lease_expires_at=None
            workflow.status="cancelled"; task=db.get(Task,workflow.task_id); task.status="cancelled"
            db.commit(); db.refresh(workflow); return workflow
        approval=(db.query(Approval).join(Task,Approval.task_id==Task.id).join(Conversation,Task.conversation_id==Conversation.id)
                  .filter(Approval.id==workflow.approval_id,Conversation.user_id==owner)
                  .with_for_update(of=(Approval,Task,Conversation)).populate_existing().one_or_none())
        if approval is None: raise HTTPException(404,"Workflow not found")
        if approval.status != "pending": raise HTTPException(409,"Approval changed; refresh before cancelling.")
        workflow=owned_workflow(db,owner,workflow_id,lock=True)
        if workflow.status != "awaiting_approval": raise HTTPException(409,"Workflow cannot be cancelled.")
        approval.status="cancelled"; workflow.status="cancelled"
        task=db.get(Task,workflow.task_id); task.status="cancelled"
        db.commit(); db.refresh(workflow); return workflow
    except HTTPException:
        db.rollback(); raise
    except Exception as exc:
        db.rollback(); logger.error("sandbox_workflow_cancel_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox workflow could not be cancelled.") from None


def _resume_claimed_workflow(db: Session, owner: UUID, workflow_id: UUID, *, claim: tuple[UUID, UUID] | None = None) -> SandboxWorkflow:
    try:
        job = db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id,user_id=owner).with_for_update().one_or_none()
        now=db.execute(select(func.clock_timestamp())).scalar_one()
        if claim:
            if job is None or job.id != claim[0] or job.status != "processing" or job.lease_token != claim[1] or job.lease_expires_at is None or job.lease_expires_at <= now:
                raise HTTPException(409,"Sandbox execution lease is no longer valid.")
        elif job is not None and job.status == "processing" and job.lease_expires_at is not None and job.lease_expires_at > now:
            raise HTTPException(409,"Sandbox execution is already in progress.")
        workflow = owned_workflow(db,owner,workflow_id,lock=True)
        approval = db.query(Approval).filter_by(id=workflow.approval_id, task_id=workflow.task_id).with_for_update().one()
        task = db.get(Task, workflow.task_id)
        if workflow.status == "completed":
            if not verified_completed_result(db,workflow,approval,task):
                raise HTTPException(409,"Completed sandbox outcome could not be verified.")
            if claim:
                # An eligible queue row can lag a verified terminal business
                # record. Close only the job locked and fenced above.
                job.status = "completed"
                job.error_code = None
                job.lease_token = None
                job.lease_expires_at = None
                job.next_attempt_at = None
                db.commit()
            return workflow
        if workflow.status == "cancelled" or (job is not None and job.status == "cancelled"):
            raise HTTPException(409,"Sandbox workflow was cancelled.")
        if job is None:
            raise HTTPException(409,'Execution job is missing; manual reconciliation is required.')
        from app.services.sandbox_job_service import MAX_ATTEMPTS
        if job.status not in {'pending','processing'} or (claim is None and job.attempts>=MAX_ATTEMPTS):
            raise HTTPException(409,'Workflow requires reconciliation before another execution.')
        if workflow.status in {'failed','expired','rejected','review_required'} or (job is not None and job.status=='failed'):
            raise HTTPException(409,'Workflow requires reconciliation before another execution.')
        if (db.query(ToolExecution.id).filter_by(task_id=task.id).first() is not None
                or db.query(SandboxLead.id).filter_by(workflow_id=workflow.id).first() is not None
                or db.query(SandboxOutbox.id).filter_by(workflow_id=workflow.id).first() is not None):
            raise HTTPException(409,'Existing execution evidence requires manual review before any replay.')
        if approval.status != "approved" or approval.approved_by != str(owner):
            raise HTTPException(409,"Workflow requires approval from its owner.")
        if workflow.approval_expires_at is None or workflow.approval_expires_at <= now:
            raise HTTPException(409,"Sandbox approval has expired or has no expiration.")
        action = approval.action_payload
        spec={CREATE_LEAD.name:CREATE_LEAD,SEND_EMAIL.name:SEND_EMAIL,ESCALATE_TICKET.name:ESCALATE_TICKET,RESOLVE_TICKET.name:RESOLVE_TICKET,UPDATE_LEAD.name:UPDATE_LEAD}.get(approval.action_type)
        if spec is None or action_digest(action) != workflow.action_hash or action.get("mode") != "SANDBOX":
            raise HTTPException(409,"Approved action does not match the original proposal.")
        # Checkpoint data never authorizes an action; the locked database
        # approval above is revalidated on every attempt. Resuming before the
        # business transaction is safe to repeat after a crash or rollback.
        with checkpoint_saver() as saver:
            graph={CREATE_LEAD.name:build_graph,SEND_EMAIL.name:build_email_graph,ESCALATE_TICKET.name:build_support_graph,RESOLVE_TICKET.name:build_support_resolution_graph,UPDATE_LEAD.name:build_lead_update_graph}[spec.name](saver)
            config={"configurable":{"thread_id":str(workflow.id)},"recursion_limit":8}
            snapshot=graph.get_state(config)
            if snapshot.next:
                state=graph.invoke(Command(resume="approved"),config)
            else:
                state=snapshot.values
            if not state.get("approval_resumed"):
                raise HTTPException(409,"Workflow checkpoint cannot be resumed.")
        before_execution=db.execute(select(func.clock_timestamp())).scalar_one()
        if workflow.approval_expires_at <= before_execution:
            raise HTTPException(409,"Sandbox approval has expired.")
        if claim and job.lease_expires_at <= before_execution:
            raise HTTPException(409,"Sandbox execution lease expired.")
        started=perf_counter()
        try:
            result = execute_tool(db,name=spec.name,mode="SANDBOX",permissions=frozenset({spec.permission}),owner=owner,workflow_id=workflow.id,payload=action)
        except DuplicateSandboxLeadError:
            raise HTTPException(409,"A sandbox lead for this company already exists.") from None
        except (ValueError,PermissionError):
            raise HTTPException(409,"Sandbox action no longer matches the approved record.") from None
        db.add(ToolExecution(task_id=task.id,tool_name=spec.name,input_data=action,output_data=result,status="success",execution_time=int((perf_counter()-started)*1000)))
        completed_step={CREATE_LEAD.name:"create_crm_lead",SEND_EMAIL.name:"send_sandbox_email",ESCALATE_TICKET.name:"escalate_ticket",RESOLVE_TICKET.name:"resolve_ticket",UPDATE_LEAD.name:"update_crm_lead"}[spec.name]
        workflow.plan = [dict(step, status="completed", result=result) if step["id"] == completed_step else step for step in workflow.plan]
        workflow.status = "completed"; task.status="completed"; task.result=result
        if job is not None:
            job.status="completed"; job.lease_token=None; job.lease_expires_at=None; job.error_code=None
        db.commit(); db.refresh(workflow)
        return workflow
    except HTTPException:
        db.rollback(); raise
    except Exception as exc:
        db.rollback()
        logger.error("sandbox_workflow_resume_failed type=%s",type(exc).__name__)
        raise HTTPException(500,"Sandbox workflow could not be resumed.") from None


def resume_workflow(db: Session, owner: UUID, workflow_id: UUID, *, claim: tuple[UUID, UUID] | None = None) -> SandboxWorkflow:
    """Explicit resume uses the same bounded claim/backoff/fencing as the worker."""
    if claim is not None:return _resume_claimed_workflow(db,owner,workflow_id,claim=claim)
    workflow=owned_workflow(db,owner,workflow_id)
    if workflow.status=='completed':return _resume_claimed_workflow(db,owner,workflow_id)
    if workflow.status in {'failed','expired','rejected','review_required','cancelled'}:
        raise HTTPException(409,'Workflow requires reconciliation before another execution.')
    approval=db.get(Approval,workflow.approval_id)
    if approval is None or approval.status!='approved' or approval.approved_by!=str(owner):
        raise HTTPException(409,'Workflow requires approval from its owner.')
    job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id,user_id=owner).one_or_none()
    if job is None:raise HTTPException(409,'Execution job is missing; manual reconciliation is required.')
    from app.services.sandbox_job_service import claim_job,record_claim_failure,failure_details
    claimed=claim_job(db,workflow_id=workflow_id)
    if claimed is None:raise HTTPException(409,'Execution is active, waiting for retry or requires reconciliation.')
    try:return _resume_claimed_workflow(db,owner,workflow_id,claim=(claimed[0],claimed[3]))
    except Exception as exc:
        _,code,retryable=failure_details(exc)
        logger.warning('sandbox_manual_resume_failed workflow_id=%s job_id=%s category=%s retryable=%s type=%s',workflow_id,claimed[0],code,retryable,type(exc).__name__)
        record_claim_failure(db,claimed[0],claimed[3],exc)
        raise
