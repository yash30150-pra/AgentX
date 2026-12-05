"""Evidence-to-approval-to-worker integration on isolated PostgreSQL."""
import json
import os
import unittest
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4,UUID
from unittest.mock import patch
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from fastapi import HTTPException
from pydantic import ValidationError
from app.core.database import get_engine
from app.core.config import get_settings
from app.models import User,SandboxLead,SandboxTicket,SandboxOutbox,Task,ToolExecution,Approval
from app.services.sandbox_workflow_service import create_workflow
from app.services.approval_service import decide
from app.services.sandbox_job_service import run_one
from app.api.routes.agent import chat
from app.schemas import ChatRequest
from app.api.routes.workspace_actions import ActionProposal,propose,listing


@unittest.skipUnless(os.environ.get('AGENTX_ISOLATED_POSTGRES_TESTS')=='1','Requires isolated PostgreSQL')
class WorkspaceActionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get('APP_ENV')!='test':raise RuntimeError('Test mode required')
        cls.engine=get_engine();url=cls.engine.url
        if (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):raise RuntimeError('Unexpected target')
        with cls.engine.connect() as conn:
            if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected identity')
        cls.factory=sessionmaker(cls.engine,expire_on_commit=False)

    def test_evidence_proposals_require_approval_and_use_durable_worker(self):
        settings=get_settings().model_copy(update={'sandbox_workflows_enabled':True})
        with self.factory() as db:
            owner=User(name='Workspace action fixture',email=f'{uuid4()}@example.test');db.add(owner);db.commit()
            lead_flow=create_workflow(db,owner.id,'Create synthetic fixture','Fixture '+str(uuid4()))
            decide(db,lead_flow.approval_id,True,owner.id)
            self.assertTrue(run_one(self.factory,workflow_id=lead_flow.id))
            db.expire_all()
            lead=db.query(SandboxLead).filter_by(workflow_id=lead_flow.id).one()
            ticket=SandboxTicket(user_id=owner.id,title='Synthetic support',description='Order delay',category='general',priority='normal',status='open');db.add(ticket);db.commit()
            objective='Review sandbox leads and tickets'
            plan={'objective':objective,'steps':[{'step_id':'leads','agent':'sales','description':'Read leads','tool':'list_sandbox_leads'},{'step_id':'tickets','agent':'support','description':'Read tickets','tool':'list_open_support_tickets'}]}
            with patch('app.tools.sandbox_read_tools.get_settings',return_value=settings),patch('app.agents.planning.generate_response',return_value=('fixture',json.dumps(plan))),patch('app.api.routes.agent.generate_response',return_value=('fixture','Synthetic recommendations')):
                analysis=chat(ChatRequest(message=objective,plan_with_gemini=True),db,owner)
            self.assertIsNone(analysis.approval_id)
            from fastapi.testclient import TestClient
            from app.main import app
            from app.core.authentication import get_current_user,get_authenticated_identity
            from app.core.database import get_db_session
            def session():
                with self.factory() as current:yield current
            app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id=owner.id)
            app.dependency_overrides[get_authenticated_identity]=lambda:SimpleNamespace(id=owner.id)
            app.dependency_overrides[get_db_session]=session
            try:
                with TestClient(app) as client,patch('app.api.routes.sandbox_workflows.get_settings',return_value=settings):
                    path=f'/api/v1/agent/tasks/{analysis.task_id}/proposals'
                    payload={'action':'update_lead','target_id':str(lead.id),'rationale':'Reason','confirm_proposal':True,'notes':'New notes'}
                    self.assertEqual(client.post(path,json=payload).status_code,422)
                    self.assertEqual(client.post(path,json={**payload,'confirm_proposal':False},headers={'Idempotency-Key':str(uuid4())}).status_code,422)
                    self.assertEqual(client.get(path).headers['cache-control'],'no-store')
                    app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id=uuid4())
                    self.assertEqual(client.get(path).status_code,404)
                with TestClient(app) as client,patch('app.api.routes.sandbox_workflows.get_settings',return_value=settings.model_copy(update={'sandbox_workflows_enabled':False})):
                    self.assertEqual(client.get(path).status_code,503)
            finally:
                for dependency in (get_current_user,get_authenticated_identity,get_db_session):app.dependency_overrides.pop(dependency,None)
            proposals=[]
            for action,target,arguments in [('update_lead',lead.id,{'notes':'Human-confirmed follow-up notes'}),('prepare_email',lead.id,{'recipient':'sandbox@example.test'}),('resolve_ticket',ticket.id,{'resolution':'Human-reviewed synthetic response'})]:
                request=ActionProposal(action=action,target_id=target,rationale='Based on the saved sandbox evidence',confirm_proposal=True,**arguments)
                key=uuid4();row=propose(analysis.task_id,request,db,owner,key)
                self.assertEqual(propose(analysis.task_id,request,db,owner,key)['id'],row['id'])
                self.assertEqual(row['approval_status'],'pending');self.assertEqual(row['plan'][0]['proposal_context']['source_task_id'],str(analysis.task_id))
                proposals.append(row)
            self.assertEqual(lead.notes,'Create synthetic fixture')
            self.assertEqual(db.query(SandboxOutbox).filter_by(user_id=owner.id).count(),0)
            self.assertEqual(ticket.status,'open')
            self.assertEqual(len(listing(analysis.task_id,db,owner)),3)
            escalation=ActionProposal(action='escalate_ticket',target_id=ticket.id,rationale='Request specialist review',confirm_proposal=True)
            concurrent_key=uuid4();barrier=threading.Barrier(2,timeout=10)
            def submit():
                with self.factory() as session:
                    barrier.wait()
                    return propose(analysis.task_id,escalation,session,SimpleNamespace(id=owner.id),concurrent_key)['id']
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures=[pool.submit(submit),pool.submit(submit)]
                created=[future.result(timeout=20) for future in futures]
            self.assertEqual(created[0],created[1])
            rejected=next(row for row in listing(analysis.task_id,db,owner) if row['id']==created[0])
            decide(db,rejected['approval_id'],False,owner.id)
            with self.assertRaises(HTTPException) as denied:listing(analysis.task_id,db,SimpleNamespace(id=uuid4()))
            self.assertEqual(denied.exception.status_code,404);db.rollback()
            for row in proposals:
                decide(db,row['approval_id'],True,owner.id)
                self.assertTrue(run_one(self.factory,workflow_id=row['id']))
                self.assertFalse(run_one(self.factory,workflow_id=row['id']))
            db.expire_all()
            self.assertEqual(db.get(SandboxLead,lead.id).notes,'Human-confirmed follow-up notes')
            self.assertEqual(db.get(SandboxTicket,ticket.id).status,'resolved')
            self.assertEqual(db.query(SandboxOutbox).filter_by(user_id=owner.id).count(),1)
            restored=listing(analysis.task_id,db,owner)
            self.assertTrue(all(row['status']=='completed' for row in restored if row['id'] in {entry['id'] for entry in proposals}))
            self.assertEqual(next(row for row in restored if row['id']==rejected['id'])['approval_status'],'rejected')
            stale=ActionProposal(action='update_lead',target_id=lead.id,rationale='Stale retry',confirm_proposal=True,notes='Another note')
            with self.assertRaises(HTTPException) as failure:propose(analysis.task_id,stale,db,owner,uuid4())
            self.assertEqual(failure.exception.status_code,409);db.rollback()
            fabricated=ActionProposal(action='update_lead',target_id=uuid4(),rationale='Unknown record',confirm_proposal=True,notes='Invalid')
            with self.assertRaises(HTTPException):propose(analysis.task_id,fabricated,db,owner,uuid4())
            db.rollback()
            source=db.get(Task,analysis.task_id)
            source.result={'tools':[{'status':'completed','tool_name':'list_sandbox_leads','output':{'mode':'SANDBOX','records':[{'id':str(lead.id),'company':lead.company,'notes':lead.notes,'notes_truncated':False}]}}]}
            db.commit()
            with self.assertRaises(HTTPException) as unverified:propose(analysis.task_id,stale,db,owner,uuid4())
            self.assertEqual(unverified.exception.status_code,409)
            self.assertIn('verified',unverified.exception.detail)


class WorkspaceProposalValidationTests(unittest.TestCase):
    def test_record_versions_compare_instants_and_reject_stale_or_naive_values(self):
        from datetime import datetime
        from app.tools.sandbox_registry import same_record_version
        actual=datetime.fromisoformat('2026-12-06T12:00:00+00:00')
        self.assertTrue(same_record_version(actual,'2026-12-06T17:30:00+05:30'))
        for value in ('2026-12-06T12:00:00.000001+00:00','2026-12-06T12:00:00','invalid'):
            self.assertFalse(same_record_version(actual,value))
    def test_explicit_consent_and_exact_argument_shape(self):
        base={'action':'update_lead','target_id':str(uuid4()),'rationale':'Reason','confirm_proposal':True,'notes':'New notes'}
        for changes in ({'confirm_proposal':False},{'confirm_proposal':1},{'recipient':'unexpected@example.test'},{'notes':' '},{'rationale':' '}):
            with self.subTest(changes=changes),self.assertRaises(ValidationError):ActionProposal.model_validate({**base,**changes})
