"""One genuine Gemini chat execution on the guarded isolated test target."""
import json
import logging
from pathlib import Path
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_engine
from app.api.routes.agent import chat
from app.models import Task, User, Conversation
from app.schemas import ChatRequest


class SafeDiagnostics(logging.Handler):
    def __init__(self):super().__init__();self.events=[]
    def emit(self,record):
        for field in ('gemini_failure','planner_failure'):
            detail=getattr(record,field,None)
            if isinstance(detail,dict):self.events.append({key:detail.get(key) for key in ('code','http_status','exception_type','provider_category') if key in detail})


def main():
    settings=get_settings();engine=get_engine();url=engine.url
    if settings.app_env!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
        raise RuntimeError('Refusing unexpected test target')
    with engine.connect() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected database identity')
    diagnostics=SafeDiagnostics();logging.getLogger().addHandler(diagnostics)
    report={'model':settings.gemini_model,'live_gemini':True}
    objective='Analyze the available sandbox CRM leads, identify potential sales opportunities, review open support tickets, and prepare a prioritized follow-up strategy. Do not modify any records or send emails.'
    try:
        with Session(engine,expire_on_commit=False) as db:
            user=User(name='Live read-only verification',email=f'{uuid4()}@example.test');db.add(user);db.commit()
            try:
                response=chat(ChatRequest(message=objective,plan_with_gemini=True),db,user)
                report.update(status=response.status,task_id=str(response.task_id),steps=[step.model_dump() for step in response.steps])
            except HTTPException as exc:
                report.update(status='http_failure',http_status=exc.status_code)
            task=db.query(Task).join(Conversation).filter(Conversation.user_id==user.id).one_or_none()
            if task:report['planner_failure_code']=(task.result or {}).get('planning',{}).get('failure_code')
    finally:
        logging.getLogger().removeHandler(diagnostics)
    report['diagnostics']=diagnostics.events
    path=Path(__file__).resolve().parents[2]/'deliverables'/'READONLY_PLANNING_VERIFICATION.json'
    path.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__=='__main__':main()
