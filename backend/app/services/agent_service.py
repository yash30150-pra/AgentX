from sqlalchemy.orm import Session
from app.models import Agent

DEFAULT_AGENTS = [("Supervisor Agent", "supervisor", "Coordinates requests and delegates specialist work."), ("Sales Agent", "sales", "Researches and qualifies leads; drafts sales actions."), ("Customer Support Agent", "support", "Classifies and resolves customer support requests.")]
def ensure_default_agents(db: Session) -> None:
    for name, agent_type, description in DEFAULT_AGENTS:
        if not db.query(Agent).filter_by(agent_type=agent_type).first(): db.add(Agent(name=name, agent_type=agent_type, description=description, status="active", configuration={}))
    db.commit()
def by_type(db: Session, agent_type: str) -> Agent: return db.query(Agent).filter_by(agent_type=agent_type).first()
