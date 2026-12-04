from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.database import get_db_session
from app.models import Agent
from app.schemas import AgentOut, Page
from app.services.agent_service import ensure_default_agents
router=APIRouter(prefix="/agents",tags=["agents"])
@router.get("",response_model=list[AgentOut])
def list_agents(page: Page=Depends(),db:Session=Depends(get_db_session)):
 ensure_default_agents(db); return db.query(Agent).offset(page.offset).limit(page.limit).all()
@router.get("/{agent_id}",response_model=AgentOut)
def get_agent(agent_id:UUID,db:Session=Depends(get_db_session)):
 item=db.get(Agent,agent_id)
 if not item: raise HTTPException(404,"Agent not found")
 return item
