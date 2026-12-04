"""Owner-scoped read access to persisted sandbox CRM leads."""
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.api.routes.sandbox_workflows import describe, enabled
from app.core.authentication import get_current_user
from app.core.database import get_db_session
from app.models import SandboxLead
from app.services.sandbox_workflow_service import create_lead_update_workflow
from app.services.sandbox_idempotency import prepare

router=APIRouter(prefix="/sandbox/leads",tags=["sandbox CRM"],dependencies=[Depends(enabled)])


class LeadResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id: UUID
    workflow_id: UUID
    company: str
    notes: str
    created_at: datetime


class LeadUpdateProposal(BaseModel):
    notes: str = Field(min_length=1,max_length=2000)


@router.get("",response_model=list[LeadResponse])
def listing(search: str = Query("",max_length=200),limit: int = Query(20,ge=1,le=100),offset: int = Query(0,ge=0),db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    query=db.query(SandboxLead).filter_by(user_id=user.id)
    if search: query=query.filter(SandboxLead.company.icontains(search,autoescape=True))
    return query.order_by(SandboxLead.created_at.desc(),SandboxLead.id).offset(offset).limit(limit).all()


@router.get("/{lead_id}",response_model=LeadResponse)
def detail(lead_id: UUID,db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    lead=db.query(SandboxLead).filter_by(id=lead_id,user_id=user.id).one_or_none()
    if lead is None: raise HTTPException(404,"Sandbox lead not found")
    return lead


@router.post("/{lead_id}/update-proposal",status_code=201)
def propose_update(lead_id: UUID,data: LeadUpdateProposal,db: Session = Depends(get_db_session),user=Depends(get_current_user),idempotency_key: UUID | None = Header(default=None, alias='Idempotency-Key')):
    if not data.notes.strip(): raise HTTPException(422,"Notes are required")
    notes=data.notes.strip()
    existing,digest=prepare(db,user.id,idempotency_key,'crm_update',{'lead_id':str(lead_id),'notes':notes})
    return describe(db,existing or create_lead_update_workflow(db,user.id,lead_id,notes,idempotency_key=idempotency_key,request_hash=digest))
