"""Explicit evidence-bound sandbox proposals; all execution uses existing HITL."""
from datetime import datetime
from typing import Literal
from uuid import UUID
from fastapi import APIRouter,Depends,Header,HTTPException,Response
from pydantic import BaseModel,ConfigDict,Field,StrictBool,model_validator
from sqlalchemy.orm import Session
from app.core.authentication import get_current_user
from app.core.database import get_db_session
from app.models import SandboxLead,SandboxTicket,SandboxWorkflow,ToolExecution
from app.services.task_progress_service import owned_task
from app.services.sandbox_idempotency import prepare
from app.services.sandbox_workflow_service import create_email_workflow,create_lead_update_workflow,create_support_workflow
from app.api.routes.sandbox_workflows import enabled,describe

router=APIRouter(prefix='/agent/tasks',tags=['Workspace proposals'],dependencies=[Depends(enabled)])


class ActionProposal(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['update_lead','prepare_email','escalate_ticket','resolve_ticket']
    target_id:UUID
    rationale:str=Field(min_length=1,max_length=1000)
    confirm_proposal:StrictBool
    notes:str | None=Field(default=None,min_length=1,max_length=2000)
    recipient:str | None=Field(default=None,min_length=3,max_length=320,pattern=r'^[^\s@]+@[^\s@]+\.[^\s@]+$')
    resolution:str | None=Field(default=None,min_length=1,max_length=10000)

    @model_validator(mode='after')
    def arguments(self):
        if self.confirm_proposal is not True:raise ValueError('Explicit proposal consent is required')
        expected={'update_lead':'notes','prepare_email':'recipient','resolve_ticket':'resolution','escalate_ticket':None}[self.action]
        if not self.rationale.strip():raise ValueError('A rationale is required')
        for key in ('notes','recipient','resolution'):
            value=getattr(self,key)
            if (key==expected and (not value or not value.strip())) or (key!=expected and value is not None):
                raise ValueError('Arguments do not match the proposed action')
        return self


@router.post('/{task_id}/proposals',status_code=201)
def propose(task_id:UUID,data:ActionProposal,db:Session=Depends(get_db_session),user=Depends(get_current_user),key:UUID=Header(alias='Idempotency-Key')):
    source=owned_task(db,user.id,task_id)
    if source.status!='completed':raise HTTPException(409,'A completed analysis is required.')
    existing,digest=prepare(db,user.id,key,'workspace_proposal',{'task_id':str(task_id),**data.model_dump(mode='json')})
    if existing:return describe(db,existing)
    lead_action=data.action in {'update_lead','prepare_email'}
    tool='list_sandbox_leads' if lead_action else 'list_open_support_tickets'
    snapshot=None
    for step in (source.result or {}).get('tools',[]):
        output=step.get('output',{})
        if step.get('status')!='completed' or step.get('tool_name')!=tool or output.get('mode')!='SANDBOX':continue
        executions=db.query(ToolExecution).filter_by(task_id=source.id,tool_name=tool,status='success').limit(11).all()
        if not any(row.output_data==output for row in executions):continue
        snapshot=next((row for row in output.get('records',[]) if row.get('id')==str(data.target_id)),None)
        if snapshot:break
    if snapshot is None:raise HTTPException(409,'The target is absent from verified sandbox read evidence.')
    model=SandboxLead if lead_action else SandboxTicket
    target=db.query(model).filter_by(id=data.target_id,user_id=user.id).with_for_update().one_or_none()
    if target is None:raise HTTPException(404,'Sandbox target not found.')
    fields=('company','notes') if lead_action else ('title','description','priority','status')
    if any(snapshot.get(field)!=getattr(target,field) for field in fields) or snapshot.get('notes_truncated') or snapshot.get('description_truncated'):
        raise HTTPException(409,'Evidence is stale or incomplete. Refresh analysis before proposing changes.')
    if snapshot.get('updated_at') and datetime.fromisoformat(snapshot['updated_at'])!=target.updated_at:
        raise HTTPException(409,'The target changed after analysis. Refresh the evidence.')
    context={'source_task_id':str(source.id),'source_tool':tool,'target_id':str(target.id),'rationale':data.rationale,'evidence':snapshot}
    options={'idempotency_key':key,'request_hash':digest,'proposal_context':context}
    if data.action=='update_lead':workflow=create_lead_update_workflow(db,user.id,target.id,data.notes,**options)
    elif data.action=='prepare_email':workflow=create_email_workflow(db,user.id,target.workflow_id,data.recipient,**options)
    else:workflow=create_support_workflow(db,user.id,target.id,resolution=data.resolution if data.action=='resolve_ticket' else None,**options)
    return describe(db,workflow)


@router.get('/{task_id}/proposals')
def listing(task_id:UUID,db:Session=Depends(get_db_session),user=Depends(get_current_user),response:Response=None):
    if response is not None:response.headers['Cache-Control']='no-store'
    owned_task(db,user.id,task_id)
    rows=db.query(SandboxWorkflow).filter(SandboxWorkflow.user_id==user.id,SandboxWorkflow.plan[0]['proposal_context']['source_task_id'].astext==str(task_id)).order_by(SandboxWorkflow.created_at.desc()).limit(20).all()
    return [describe(db,row) for row in rows]
