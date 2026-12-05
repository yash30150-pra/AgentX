"""Validated sandbox tool definitions; live providers are never called here."""
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from app.models import SandboxEmailDraft, SandboxLead, SandboxOutbox, SandboxTicket


class DuplicateSandboxLeadError(ValueError):
    """An owner already has a sandbox lead with this normalized company name."""


def same_record_version(actual,expected):
    try:
        parsed=datetime.fromisoformat(expected)
        return parsed.tzinfo is not None and actual.tzinfo is not None and parsed==actual
    except (ValueError,TypeError):return False


class CreateLeadInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation_id: str = Field(min_length=36,max_length=36)
    company: str = Field(min_length=1,max_length=200)
    notes: str = Field(min_length=1,max_length=2000)
    mode: str


class CreateLeadOutput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    mode: str
    lead_id: str
    company: str
    verified: bool


class SendEmailInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    operation_id: str = Field(min_length=36,max_length=36)
    draft_id: str = Field(min_length=36,max_length=36)
    recipient: str = Field(min_length=3,max_length=320,pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    subject: str = Field(min_length=1,max_length=250,pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1,max_length=10000)
    mode: str


class SendEmailOutput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    mode: str
    outbox_id: str
    verified: bool


class EscalateTicketInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    operation_id: str = Field(min_length=36,max_length=36)
    ticket_id: str = Field(min_length=36,max_length=36)
    expected_updated_at: str = Field(min_length=1,max_length=64)
    expected_status: str = "open"
    response: str = Field(min_length=1,max_length=10000)
    status: str
    mode: str


class EscalateTicketOutput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    mode: str
    ticket_id: str
    status: str
    verified: bool


class UpdateLeadInput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    operation_id: str = Field(min_length=36,max_length=36)
    lead_id: str = Field(min_length=36,max_length=36)
    expected_updated_at: str = Field(min_length=1,max_length=64)
    notes: str = Field(min_length=1,max_length=2000)
    mode: str


class UpdateLeadOutput(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    mode: str
    lead_id: str
    verified: bool


@dataclass(frozen=True)
class SandboxToolSpec:
    name: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    permission: str
    risk: str
    mode: str
    statement_timeout_ms: int
    retry_policy: str
    idempotency: str
    verification: str


CREATE_LEAD = SandboxToolSpec("sandbox_create_crm_lead",CreateLeadInput,CreateLeadOutput,
                              "sandbox:crm:write","business_mutation","SANDBOX",5000,
                              "bounded_job_retry","unique_workflow_id","database_readback")
SEND_EMAIL = SandboxToolSpec("sandbox_send_email",SendEmailInput,SendEmailOutput,
                             "sandbox:email:send","business_mutation","SANDBOX",5000,
                             "bounded_job_retry","unique_workflow_and_draft","database_readback")
ESCALATE_TICKET = SandboxToolSpec("sandbox_escalate_ticket",EscalateTicketInput,EscalateTicketOutput,
                                  "sandbox:support:update","business_mutation","SANDBOX",5000,
                                  "bounded_job_retry","workflow_and_ticket_version","database_readback")
RESOLVE_TICKET = SandboxToolSpec("sandbox_resolve_ticket",EscalateTicketInput,EscalateTicketOutput,
                                 "sandbox:support:update","business_mutation","SANDBOX",5000,
                                 "bounded_job_retry","workflow_and_ticket_version","database_readback")
UPDATE_LEAD = SandboxToolSpec("sandbox_update_crm_lead",UpdateLeadInput,UpdateLeadOutput,
                              "sandbox:crm:write","business_mutation","SANDBOX",5000,
                              "bounded_job_retry","workflow_and_lead_version","database_readback")
REGISTRY = {spec.name:spec for spec in (CREATE_LEAD,SEND_EMAIL,ESCALATE_TICKET,RESOLVE_TICKET,UPDATE_LEAD)}


def execute_create_lead(db: Session, *, owner: UUID, workflow_id: UUID, payload: dict[str, Any]) -> dict[str, Any]:
    """Run only after the caller has revalidated ownership and exact approval."""
    data=CreateLeadInput.model_validate(payload)
    if data.mode != "SANDBOX": raise ValueError("Invalid execution mode")
    UUID(data.operation_id)
    # PostgreSQL enforces this per statement for this transaction; this is not
    # a hard deadline for the entire workflow or non-database work.
    db.execute(text("SET LOCAL statement_timeout = '5000ms'"))
    # Serialize this owner's creates so two workers cannot both pass the
    # duplicate check. This protects application-mediated writes; it is not a
    # database uniqueness constraint against direct SQL or older app versions.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:owner_key, 0))"),{"owner_key":f"agentx:sandbox:lead:{owner}"})
    duplicate=(db.query(SandboxLead.id).filter(SandboxLead.user_id==owner,
               func.lower(func.btrim(SandboxLead.company))==func.lower(func.btrim(data.company))).first())
    if duplicate is not None: raise DuplicateSandboxLeadError("A sandbox lead for this company already exists")
    lead=SandboxLead(user_id=owner,workflow_id=workflow_id,company=data.company,notes=data.notes)
    db.add(lead); db.flush()
    verified=db.query(SandboxLead).filter_by(id=lead.id,user_id=owner,workflow_id=workflow_id).one()
    return CreateLeadOutput(mode="SANDBOX",lead_id=str(verified.id),company=verified.company,verified=True).model_dump()


def execute_tool(db: Session, *, name: str, mode: str, permissions: frozenset[str], owner: UUID, workflow_id: UUID, payload: dict[str,Any]) -> dict[str,Any]:
    """Dispatch only a registered sandbox tool after trusted policy approval."""
    spec=REGISTRY.get(name)
    if spec is None or mode != spec.mode or spec.permission not in permissions:
        raise PermissionError("Sandbox tool is unavailable or unauthorized")
    if not isinstance(owner,UUID) or not isinstance(workflow_id,UUID):
        raise ValueError("Trusted execution context is required")
    validated=spec.input_schema.model_validate(payload).model_dump()
    if name == CREATE_LEAD.name:
        result=execute_create_lead(db,owner=owner,workflow_id=workflow_id,payload=validated)
    elif name == SEND_EMAIL.name:
        data=SendEmailInput.model_validate(validated)
        if data.mode != "SANDBOX": raise ValueError("Invalid execution mode")
        UUID(data.operation_id)
        draft=db.query(SandboxEmailDraft).filter_by(id=UUID(data.draft_id),workflow_id=workflow_id,user_id=owner).with_for_update().one_or_none()
        if draft is None or (draft.recipient,draft.subject,draft.body)!=(data.recipient,data.subject,data.body):
            raise ValueError("Draft does not match approved action")
        db.execute(text("SET LOCAL statement_timeout = '5000ms'"))
        entry=SandboxOutbox(user_id=owner,workflow_id=workflow_id,draft_id=draft.id,recipient=draft.recipient,subject=draft.subject,body=draft.body)
        db.add(entry); db.flush()
        verified=db.query(SandboxOutbox).filter_by(id=entry.id,user_id=owner,workflow_id=workflow_id,draft_id=draft.id).one()
        result=SendEmailOutput(mode="SANDBOX",outbox_id=str(verified.id),verified=True).model_dump()
    elif name in {ESCALATE_TICKET.name,RESOLVE_TICKET.name}:
        data=EscalateTicketInput.model_validate(validated)
        expected_result="escalated" if name == ESCALATE_TICKET.name else "resolved"
        if data.mode != "SANDBOX" or data.status != expected_result or data.expected_status not in {"open","escalated"}: raise ValueError("Invalid execution mode or ticket state")
        UUID(data.operation_id)
        ticket=db.query(SandboxTicket).filter_by(id=UUID(data.ticket_id),user_id=owner).with_for_update().one_or_none()
        if ticket is None or ticket.status != data.expected_status or not same_record_version(ticket.updated_at,data.expected_updated_at):
            raise ValueError("Ticket no longer matches the approved action")
        db.execute(text("SET LOCAL statement_timeout = '5000ms'"))
        ticket.status=data.status; ticket.response=data.response; db.flush(); db.refresh(ticket)
        result=EscalateTicketOutput(mode="SANDBOX",ticket_id=str(ticket.id),status=ticket.status,verified=True).model_dump()
    elif name == UPDATE_LEAD.name:
        data=UpdateLeadInput.model_validate(validated)
        if data.mode != "SANDBOX": raise ValueError("Invalid execution mode")
        UUID(data.operation_id)
        lead=db.query(SandboxLead).filter_by(id=UUID(data.lead_id),user_id=owner).with_for_update().one_or_none()
        if lead is None or not same_record_version(lead.updated_at,data.expected_updated_at):
            raise ValueError("Lead no longer matches the approved action")
        db.execute(text("SET LOCAL statement_timeout = '5000ms'"))
        lead.notes=data.notes; db.flush(); db.refresh(lead)
        result=UpdateLeadOutput(mode="SANDBOX",lead_id=str(lead.id),verified=True).model_dump()
    else:
        raise PermissionError("Sandbox tool is unavailable or unauthorized")
    return spec.output_schema.model_validate(result).model_dump()
