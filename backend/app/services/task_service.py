from sqlalchemy.orm import Session
from app.models import Task
def create(db: Session, agent_id, conversation_id, title, description):
    item=Task(agent_id=agent_id,conversation_id=conversation_id,title=title,description=description,status="running",priority="normal"); db.add(item); db.commit(); db.refresh(item); return item
def _terminal(db, task, result, state):
    from app.services.task_progress_service import TRACKING
    from fastapi import HTTPException
    if (getattr(task,'result',None) or {}).get('execution_tracking')==TRACKING:
        db.refresh(task,with_for_update=True)
        if task.status!='running':
            raise HTTPException(409,'Task execution has already stopped.')
    task.status=state
    task.result={**(getattr(task,'result',None) or {}),**result,'execution_status':state}
    db.commit()

def finish(db: Session, task: Task, result: dict): _terminal(db,task,result,'completed')
def fail(db: Session, task: Task, result: dict): _terminal(db,task,result,'failed')
