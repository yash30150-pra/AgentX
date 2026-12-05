"""Read-only outcome inspection on the explicitly isolated local database."""
import argparse
import json
from datetime import datetime,timezone
from pathlib import Path
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_engine
from app.models import Approval,SandboxWorkflow,SandboxExecutionJob,SandboxLead,Task,ToolExecution
from app.services.sandbox_workflow_service import verified_completed_result,action_digest


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--operation-id',type=UUID,required=True)
    parser.add_argument('--historical-job-id',type=UUID,action='append',default=[]);args=parser.parse_args()
    if len(args.historical_job_id)>10:parser.error('At most ten historical jobs may be inspected')
    engine=get_engine();url=engine.url
    if get_settings().app_env!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):raise RuntimeError('Unexpected database target')
    with engine.connect() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected connected identity')
    with Session(engine) as db:
        approval=db.query(Approval).filter(Approval.action_payload['operation_id'].astext==str(args.operation_id)).one()
        workflow=db.query(SandboxWorkflow).filter_by(approval_id=approval.id).one()
        job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow.id).one()
        task=db.get(Task,workflow.task_id)
        lead=db.get(SandboxLead,UUID(approval.action_payload['lead_id']))
        query=db.query(SandboxExecutionJob,SandboxWorkflow).join(SandboxWorkflow,SandboxWorkflow.id==SandboxExecutionJob.workflow_id).filter(SandboxExecutionJob.status=='failed',SandboxExecutionJob.error_code=='authorization_or_state_conflict')
        if args.historical_job_id:query=query.filter(SandboxExecutionJob.id.in_(args.historical_job_id))
        historical=query.order_by(SandboxExecutionJob.updated_at.desc()).limit(10).all()
        report={'operation_id':str(args.operation_id),'workflow_id':str(workflow.id),'job_id':str(job.id),'lead_id':str(lead.id),
                'job_status':job.status,'attempts':job.attempts,'approval_status':approval.status,
                'owner_approved':approval.approved_by==str(workflow.user_id),'payload_hash_matches':action_digest(approval.action_payload)==workflow.action_hash,
                'notes_match_approved':lead.user_id==workflow.user_id and lead.notes==approval.action_payload['notes'],
                'successful_executions':db.query(ToolExecution).filter_by(task_id=task.id,status='success').count(),
                'outcome_verified':verified_completed_result(db,workflow,approval,task),'historical_sample_size':len(historical),
                'historical_expired_at_failure':sum(flow.approval_expires_at is not None and flow.approval_expires_at<=item.updated_at for item,flow in historical),
                'historical_currently_expired':sum(flow.approval_expires_at is None or flow.approval_expires_at<=datetime.now(timezone.utc) for item,flow in historical),
                'inspection_only':True,'replayed':False}
    path=Path(__file__).resolve().parents[2]/'deliverables'/'WORKER_OPERATION_VERIFICATION.json'
    path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))


if __name__=='__main__':main()
