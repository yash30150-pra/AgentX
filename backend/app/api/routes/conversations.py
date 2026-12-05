from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from app.core.database import get_db_session
from app.core.authentication import get_current_user
from app.models import Conversation, Message
from app.schemas import ConversationCreate, ConversationOut, MessageOut, Page
from app.services.conversation_service import ConversationReferenceNotFound, create
router=APIRouter(prefix="/conversations",tags=["conversations"])
@router.post("",response_model=ConversationOut,status_code=201)
def create_conversation(data:ConversationCreate,db:Session=Depends(get_db_session),user=Depends(get_current_user)):
 try:
  return create(db,data.title,user.id)
 except ConversationReferenceNotFound as exc:
  raise HTTPException(status_code=404, detail=str(exc)) from exc
@router.get("",response_model=list[ConversationOut])
def list_conversations(page:Page=Depends(),db:Session=Depends(get_db_session),user=Depends(get_current_user),response:Response=None):
 if response is not None:response.headers["Cache-Control"]="no-store"
 return db.query(Conversation).filter(Conversation.user_id==user.id).order_by(Conversation.created_at.desc(),Conversation.id.desc()).offset(page.offset).limit(page.limit).all()
@router.get("/{conversation_id}",response_model=ConversationOut)
def get_conversation(conversation_id:UUID,db:Session=Depends(get_db_session),user=Depends(get_current_user),response:Response=None):
 if response is not None:response.headers["Cache-Control"]="no-store"
 item=db.query(Conversation).filter_by(id=conversation_id,user_id=user.id).one_or_none()
 if not item: raise HTTPException(404,"Conversation not found")
 return item
@router.get("/{conversation_id}/messages",response_model=list[MessageOut])
def messages(conversation_id:UUID,page:Page=Depends(),db:Session=Depends(get_db_session),user=Depends(get_current_user),response:Response=None):
 if response is not None:response.headers["Cache-Control"]="no-store"
 if not db.query(Conversation).filter_by(id=conversation_id,user_id=user.id).one_or_none(): raise HTTPException(404,"Conversation not found")
 return db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.created_at,Message.id).offset(page.offset).limit(page.limit).all()
