"""Read-only persistence inspection of supplied isolated-test task IDs."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID
from fastapi import Response
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import Task, Conversation, Message
from app.api.routes.agent import task_progress
from app.api.routes.conversations import get_conversation


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--task-id',type=UUID,action='append',required=True)
    args=parser.parse_args()
    if len(args.task_id)>10:parser.error('At most ten task IDs are supported')
    engine=get_engine();url=engine.url
    if get_settings().app_env!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
        raise RuntimeError('Unexpected database target')
    with engine.connect() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected database identity')
    report=[]
    for identity in args.task_id:
        with Session(engine) as db:
            task=db.get(Task,identity)
            if task is None:report.append({'task_id':str(identity),'found':False});continue
            conversation=db.get(Conversation,task.conversation_id)
            owner=conversation.user_id;conversation_id=conversation.id
        # Reopen using a fresh session. This verifies persistence and route
        # ownership filters; it does not impersonate a live browser session.
        with Session(engine) as db:
            response=Response()
            task=task_progress(identity,response,db,SimpleNamespace(id=owner))
            reopened=get_conversation(conversation_id,db,SimpleNamespace(id=owner))
            result=task.result or {}
            count=db.query(Message).filter_by(conversation_id=conversation_id,role='assistant',content=result.get('response','')).count()
            report.append({'task_id':str(task.id),'found':True,'status':task.status,'same_task_reloaded':task.id==identity,'conversation_reopened':reopened.id==conversation_id,'matching_assistant_messages':count,'step_statuses':[row.get('status') for row in result.get('tools',[])]})
    evidence={'scope':'Read-only isolated PostgreSQL and owner-filtered route reload, without browser authentication or generation','tasks':report}
    path=Path(__file__).resolve().parents[2]/'deliverables'/'TASK_RESTORATION_VERIFICATION.json'
    path.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps(evidence))


if __name__=='__main__':main()
