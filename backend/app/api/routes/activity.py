from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db_session
from app.core.authentication import get_current_user
from app.models import ToolExecution, Task, Conversation
from app.schemas import ActivityOut, Page
router=APIRouter(prefix="/activity",tags=["activity"])
@router.get("",response_model=list[ActivityOut])
def listing(page:Page=Depends(),db:Session=Depends(get_db_session),user=Depends(get_current_user)): return db.query(ToolExecution).join(Task,ToolExecution.task_id==Task.id).join(Conversation,Task.conversation_id==Conversation.id).filter(Conversation.user_id==user.id).order_by(ToolExecution.created_at.desc()).offset(page.offset).limit(page.limit).all()
@router.get("/{execution_id}",response_model=ActivityOut)
def detail(execution_id:UUID,db:Session=Depends(get_db_session),user=Depends(get_current_user)):
 item=db.query(ToolExecution).join(Task,ToolExecution.task_id==Task.id).join(Conversation,Task.conversation_id==Conversation.id).filter(Conversation.user_id==user.id,ToolExecution.id==execution_id).one_or_none()
 if not item: raise HTTPException(404,"Activity not found")
 return item
