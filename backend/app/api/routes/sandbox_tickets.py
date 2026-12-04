"""Owner-scoped sandbox tickets; escalation requires a separate approval."""
from datetime import datetime
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session
from app.api.routes.sandbox_workflows import describe, enabled
from app.core.authentication import get_current_user
from app.core.config import get_settings
from app.services.embedding_service import EmbeddingServiceError, generate_query_embedding
from app.services.knowledge_retrieval_service import search_owned_chunks
from app.core.database import get_db_session
from app.models import SandboxTicket
from app.services.sandbox_workflow_service import create_support_workflow
from app.tools.support_tools import ClassifySupportTicket

router=APIRouter(prefix="/sandbox/tickets",tags=["sandbox support"],dependencies=[Depends(enabled)])


class TicketCreate(BaseModel):
    title: str = Field(min_length=1,max_length=250)
    description: str = Field(min_length=1,max_length=10000)


class TicketResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id: UUID
    title: str
    description: str
    category: str
    priority: str
    status: str
    response: str | None
    created_at: datetime
    updated_at: datetime


class ResolutionRequest(BaseModel):
    response: str = Field(min_length=1,max_length=10000)


@router.post("",response_model=TicketResponse,status_code=201)
def create(data: TicketCreate,db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    if not data.title.strip() or not data.description.strip(): raise HTTPException(422,"Title and description are required")
    classification=ClassifySupportTicket().run({"message":data.description})
    ticket=SandboxTicket(user_id=user.id,title=data.title.strip(),description=data.description.strip(),category=classification["category"],priority=classification["urgency"],status="open")
    db.add(ticket); db.commit(); db.refresh(ticket); return ticket


@router.get("",response_model=list[TicketResponse])
def listing(limit: int = Query(20,ge=1,le=100),offset: int = Query(0,ge=0),db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    return db.query(SandboxTicket).filter_by(user_id=user.id).order_by(SandboxTicket.created_at.desc(),SandboxTicket.id).offset(offset).limit(limit).all()


@router.get("/{ticket_id}",response_model=TicketResponse)
def detail(ticket_id: UUID,db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    ticket=db.query(SandboxTicket).filter_by(id=ticket_id,user_id=user.id).one_or_none()
    if ticket is None: raise HTTPException(404,"Sandbox ticket not found")
    return ticket


@router.post("/{ticket_id}/escalation",status_code=201)
def propose_escalation(ticket_id: UUID,db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    return describe(db,create_support_workflow(db,user.id,ticket_id))


class TicketSource(BaseModel):
    document_id: UUID
    document_name: str
    chunk_index: int


@router.post("/{ticket_id}/sources", response_model=list[TicketSource])
def ticket_sources(ticket_id: UUID, response: Response, db: Session = Depends(get_db_session), user=Depends(get_current_user)):
    """Retrieve passages for human review. Only the ticket description goes to the embedding provider."""
    ticket = detail(ticket_id, db, user)
    settings = get_settings()
    if not settings.knowledge_chat_enabled:
        raise HTTPException(503, "Document knowledge is disabled.")
    try:
        vector = generate_query_embedding(ticket.description)
    except EmbeddingServiceError:
        raise HTTPException(502, "Document search is unavailable.") from None
    chunks = search_owned_chunks(db, user.id, vector, embedding_model=settings.gemini_embedding_model,
                                 dimensions=settings.gemini_embedding_dimensions, top_k=settings.knowledge_top_k,
                                 max_distance=settings.knowledge_max_distance)
    response.headers["Cache-Control"] = "no-store"
    return [TicketSource(document_id=row.document_id, document_name=row.document_name, chunk_index=row.chunk_index)
            for row in chunks]


@router.post("/{ticket_id}/resolution",status_code=201)
def propose_resolution(ticket_id: UUID,data: ResolutionRequest,db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    if not data.response.strip(): raise HTTPException(422,"Resolution response is required")
    return describe(db,create_support_workflow(db,user.id,ticket_id,resolution=data.response.strip()))
