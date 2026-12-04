from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Header
from sqlalchemy.orm import Session
from app.core.database import get_db_session
from app.core.authentication import get_current_user
from app.models import Approval, Task, Conversation
from app.schemas import ApprovalDecision, ApprovalOut, Page
from app.services.approval_service import decide
router=APIRouter(prefix="/approvals",tags=["approvals"])
def owned(db,user): return db.query(Approval).join(Task,Approval.task_id==Task.id).join(Conversation,Task.conversation_id==Conversation.id).filter(Conversation.user_id==user.id)
@router.get("",response_model=list[ApprovalOut])
def list_items(page:Page=Depends(),db:Session=Depends(get_db_session),user=Depends(get_current_user)): return owned(db,user).order_by(Approval.created_at.desc()).offset(page.offset).limit(page.limit).all()
@router.get("/{approval_id}",response_model=ApprovalOut)
def item(approval_id:UUID,db:Session=Depends(get_db_session),user=Depends(get_current_user)):
 value=owned(db,user).filter(Approval.id==approval_id).one_or_none()
 if not value: raise HTTPException(404,"Approval not found")
 return value
@router.post("/{approval_id}/approve",response_model=ApprovalOut)
def approve(approval_id:UUID,data:ApprovalDecision,db:Session=Depends(get_db_session),user=Depends(get_current_user),idempotency_key:UUID | None=Header(default=None,alias='Idempotency-Key')):
 return decide(db,approval_id,True,user.id,decision_key=idempotency_key)
@router.post("/{approval_id}/reject",response_model=ApprovalOut)
def reject(approval_id:UUID,data:ApprovalDecision,db:Session=Depends(get_db_session),user=Depends(get_current_user),idempotency_key:UUID | None=Header(default=None,alias='Idempotency-Key')):
 return decide(db,approval_id,False,user.id,data.rejection_reason,decision_key=idempotency_key)
