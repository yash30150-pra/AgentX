from sqlalchemy.orm import Session
from app.models import Task
def create(db: Session, agent_id, conversation_id, title, description):
    item=Task(agent_id=agent_id,conversation_id=conversation_id,title=title,description=description,status="running",priority="normal"); db.add(item); db.commit(); db.refresh(item); return item
def finish(db: Session, task: Task, result: dict): task.status="completed"; task.result=result; db.commit()
def fail(db: Session, task: Task, result: dict): task.status="failed"; task.result=result; db.commit()
