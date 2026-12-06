"""Concurrent HTTP progress and interruption tests on guarded local PostgreSQL."""
import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import patch

from fastapi import Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from app.core.authentication import get_authenticated_identity, get_current_user
from app.core.database import get_db_session, get_engine
from app.main import app
from app.models import Conversation, Message, Task, ToolExecution, User
from app.services.task_progress_service import TRACKING, owned_task, persist_progress, reconcile


@unittest.skipUnless(os.environ.get('AGENTX_ISOLATED_POSTGRES_TESTS')=='1','Requires isolated PostgreSQL')
class TaskProgressIntegrationTests(unittest.TestCase):
    def test_existing_adaptive_task_reopens_without_execution(self):
        from uuid import UUID
        identity=UUID('b2ab2783-c96e-432a-85d7-0d871a835fd1')
        with self.factory() as db:
            task=db.get(Task,identity)
            if task is None:self.skipTest('Operator acceptance task is absent from this isolated database')
            owner=db.get(Conversation,task.conversation_id).user_id
            conversation_id=task.conversation_id
            before=db.query(ToolExecution).filter_by(task_id=identity).count()
            expected_messages=[str(row.id) for row in db.query(Message).filter_by(conversation_id=conversation_id).order_by(Message.created_at,Message.id).limit(100).all()]
        def user(authorization:str=Header(default='')):return SimpleNamespace(id=owner if authorization=='Bearer owner' else uuid4())
        def session():
            with self.factory() as db:yield db
        for dependency in (get_authenticated_identity,get_current_user):app.dependency_overrides[dependency]=user
        app.dependency_overrides[get_db_session]=session
        try:
            with TestClient(app) as client,patch('app.agents.planning.generate_response') as planning,patch('app.api.routes.agent.generate_response') as generation:
                headers={'Authorization':'Bearer owner'}
                self.assertEqual(client.get(f'/api/v1/conversations/{identity}',headers=headers).status_code,404)
                for _ in range(2):
                    restored=client.get(f'/api/v1/agent/tasks/{identity}',headers=headers)
                    self.assertEqual(restored.status_code,200)
                    self.assertEqual(restored.json()['conversation_id'],str(conversation_id))
                    response=client.get(f'/api/v1/conversations/{conversation_id}/messages?limit=100',headers=headers)
                    self.assertEqual(response.status_code,200);self.assertEqual(response.headers['cache-control'],'no-store')
                    self.assertEqual([row['id'] for row in response.json()],expected_messages)
                    self.assertTrue(any(row['content']==restored.json()['result']['response'] for row in response.json()))
                    tasks=client.get('/api/v1/agent/tasks',params={'conversation_id':str(conversation_id)},headers=headers).json()
                    self.assertIn(str(identity),[row['id'] for row in tasks])
                for path in (f'/api/v1/agent/tasks/{identity}',f'/api/v1/conversations/{conversation_id}',f'/api/v1/conversations/{conversation_id}/messages'):
                    self.assertEqual(client.get(path,headers={'Authorization':'Bearer other'}).status_code,404)
                planning.assert_not_called();generation.assert_not_called()
            with self.factory() as db:self.assertEqual(db.query(ToolExecution).filter_by(task_id=identity).count(),before)
        finally:
            for dependency in (get_authenticated_identity,get_current_user,get_db_session):app.dependency_overrides.pop(dependency,None)
    def test_empty_ticket_read_skips_classification_and_preserves_review_progress(self):
        from app.api.routes.agent import chat
        from app.schemas import ChatRequest
        from app.core.config import get_settings
        from app.models import SandboxTicket
        settings=get_settings().model_copy(update={'sandbox_workflows_enabled':True})
        objective='Review sandbox tickets'
        plan={'objective':objective,'steps':[
            {'step_id':'tickets','agent':'support','description':'Read tickets','tool':'list_open_support_tickets'},
            {'step_id':'classify','agent':'support','description':'Classify owned tickets','tool':'classify_support_ticket','depends_on':['tickets'],'requires_records_from':['tickets']},
            {'step_id':'review','agent':'supervisor','description':'Review evidence','depends_on':['classify']}]}
        for has_ticket in (False,True):
            with self.subTest(has_ticket=has_ticket),self.factory() as db:
                owner=User(name='Conditional fixture',email=f'{uuid4()}@example.test');db.add(owner);db.flush()
                if has_ticket:db.add(SandboxTicket(user_id=owner.id,title='Synthetic outage',description='Service outage',category='general',priority='urgent',status='open'))
                db.commit()
                with patch('app.tools.sandbox_read_tools.get_settings',return_value=settings),patch('app.agents.planning.generate_response',return_value=('fixture',json.dumps(plan))),patch('app.api.routes.agent.generate_response',return_value=('fixture','Synthetic evidence summary')):
                    result=chat(ChatRequest(message=objective,plan_with_gemini=True),db,owner)
                self.assertEqual(result.status,'completed')
                task=db.get(Task,result.task_id);rows=task.result['tools']
                self.assertEqual(rows[1]['status'],'completed' if has_ticket else 'skipped')
                self.assertEqual(rows[2]['status'],'review_only')
                executions=db.query(ToolExecution).filter_by(task_id=task.id,tool_name='classify_support_ticket').all()
                self.assertEqual(len(executions),int(has_ticket))
                if has_ticket:
                    self.assertEqual(executions[0].output_data['classifications'][0]['ticket_id'],str(db.query(SandboxTicket).filter_by(user_id=owner.id).one().id))
                else:self.assertEqual(rows[1]['skip_reason'],'required_records_absent')
    def test_reported_read_analysis_uses_owned_sandbox_records_without_approval(self):
        from app.api.routes.agent import chat
        from app.schemas import ChatRequest
        from app.models import SandboxLead, SandboxTicket, Approval
        from app.core.config import get_settings
        from app.services.sandbox_workflow_service import create_workflow
        from tests.test_action_intent import REPORTED
        settings=get_settings().model_copy(update={'sandbox_workflows_enabled':True})
        plan={'objective':REPORTED,'steps':[
            {'step_id':'leads','agent':'sales','description':'Review owned leads','tool':'list_sandbox_leads'},
            {'step_id':'tickets','agent':'support','description':'Review open tickets','tool':'list_open_support_tickets','depends_on':['leads']}]}
        with self.factory() as db:
            owner=User(name='Analysis fixture',email=f'{uuid4()}@example.test');other=User(name='Other fixture',email=f'{uuid4()}@example.test')
            db.add_all([owner,other]);db.commit()
            for user in (owner,other):
                workflow=create_workflow(db,user.id,'Synthetic fixture preparation','Fixture '+str(user.id))
                db.add(SandboxLead(user_id=user.id,workflow_id=workflow.id,company='Fixture '+str(user.id),notes='Synthetic notes'))
                for status in ('open','resolved'):
                    db.add(SandboxTicket(user_id=user.id,title='Fixture',description='Synthetic issue',category='general',priority='normal',status=status))
            db.commit()
            with patch('app.tools.sandbox_read_tools.get_settings',return_value=settings),patch('app.agents.planning.generate_response',return_value=('fixture',json.dumps(plan))) as planner,patch('app.api.routes.agent.generate_response',return_value=('fixture','Prioritized synthetic strategy')):
                response=chat(ChatRequest(message=REPORTED,plan_with_gemini=True),db,owner)
            planner.assert_called_once()
            self.assertEqual(response.status,'completed');self.assertIsNone(response.approval_id)
            task=db.get(Task,response.task_id)
            self.assertEqual([row['status'] for row in task.result['tools']],['completed','completed'])
            leads,tickets=[row['output']['records'] for row in task.result['tools']]
            self.assertEqual([row['company'] for row in leads],['Fixture '+str(owner.id)])
            self.assertEqual(len(tickets),1);self.assertEqual(tickets[0]['status'],'open')
            self.assertEqual(db.query(Approval).filter_by(task_id=task.id).count(),0)
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task.id,status='success').count(),2)
            self.assertEqual([step.status for step in response.steps],['completed','completed'])
            with patch('app.agents.planning.generate_response') as mutation_planner,patch('app.api.routes.agent.generate_response') as summary:
                mutation=chat(ChatRequest(message='Review leads, then update CRM notes.',plan_with_gemini=True),db,owner)
                mutation_planner.assert_not_called();summary.assert_not_called()
            self.assertEqual(mutation.status,'awaiting_approval')
            self.assertEqual(db.get(Approval,mutation.approval_id).status,'pending')
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=mutation.task_id).count(),0)
            with patch('app.agents.planning.generate_response',return_value=('fixture','invalid JSON')),patch('app.api.routes.agent.generate_response') as summary:
                fallback=chat(ChatRequest(message=REPORTED,plan_with_gemini=True),db,owner)
                summary.assert_not_called()
            self.assertEqual(fallback.status,'failed');self.assertIsNone(fallback.approval_id)
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=fallback.task_id).count(),0)
            from app.tools.sandbox_read_tools import ListSandboxLeads
            with patch('app.tools.sandbox_read_tools.get_settings',return_value=settings.model_copy(update={'sandbox_workflows_enabled':False})):
                with self.assertRaises(PermissionError):ListSandboxLeads(db,owner.id).run({})
    @classmethod
    def setUpClass(cls):
        if os.environ.get('APP_ENV')!='test': raise RuntimeError('Test mode required')
        cls.engine=get_engine();url=cls.engine.url
        if (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
            raise RuntimeError('Unexpected database target')
        with cls.engine.connect() as conn:
            if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):
                raise RuntimeError('Unexpected connected identity')
            if conn.scalar(text('select version_num from alembic_version'))!='20261204_02': raise RuntimeError('Unexpected schema')
        cls.factory=sessionmaker(cls.engine,expire_on_commit=False)

    def test_progress_is_visible_before_completion_and_reconciliation_is_owner_scoped(self):
        started,release=threading.Event(),threading.Event()
        planning_started,planning_release=threading.Event(),threading.Event()
        objective='Review this synthetic lead'
        plan={'objective':objective,'steps':[{'step_id':'lookup','agent':'sales','description':'Look up lead','tool':'search_leads'}]}
        with self.factory() as db:
            owner=User(name='Progress fixture',email=f'{uuid4()}@example.test')
            db.add(owner);db.flush()
            convo=Conversation(user_id=owner.id,title='Progress fixture',status='open');db.add(convo);db.commit()
            owner_id,conversation_id=owner.id,convo.id
        def identity(authorization:str=Header(default='')):
            return SimpleNamespace(id=owner_id if authorization=='Bearer owner' else uuid4())
        def session():
            with self.factory() as db: yield db
        def blocked_lookup(payload):
            started.set()
            if not release.wait(20): raise RuntimeError('Test synchronization expired')
            return {'leads':[],'mode':'mock'}
        def blocked_plan(prompt,**options):
            planning_started.set()
            if not planning_release.wait(20):raise RuntimeError('Planning test synchronization expired')
            return 'fixture',json.dumps(plan)
        app.dependency_overrides[get_authenticated_identity]=identity
        app.dependency_overrides[get_current_user]=identity
        app.dependency_overrides[get_db_session]=session
        try:
            with TestClient(app) as client, patch('app.agents.planning.generate_response',side_effect=blocked_plan), patch('app.api.routes.agent.generate_response',return_value=('fixture','Synthetic final response')), patch('app.tools.crm_tools.SearchLeads.run',side_effect=blocked_lookup):
                with ThreadPoolExecutor(max_workers=1) as executor:
                    future=executor.submit(client.post,'/api/v1/agent/chat',json={'conversation_id':str(conversation_id),'message':objective,'plan_with_gemini':True},headers={'Authorization':'Bearer owner'})
                    try:
                        self.assertTrue(planning_started.wait(20))
                        planning=client.get('/api/v1/agent/tasks',params={'conversation_id':str(conversation_id)},headers={'Authorization':'Bearer owner'})
                        self.assertEqual(planning.headers['cache-control'],'no-store')
                        self.assertEqual(planning.json()[0]['result']['execution_status'],'planning')
                        planning_release.set()
                        self.assertTrue(started.wait(20))
                        rows=client.get('/api/v1/agent/tasks',params={'conversation_id':str(conversation_id)},headers={'Authorization':'Bearer owner'}).json()
                        self.assertEqual(len(rows),1)
                        task=rows[0];path='/api/v1/agent/tasks/'+task['id']
                        self.assertEqual(task['status'],'running')
                        self.assertEqual(task['result']['active_step'],'lookup')
                        self.assertFalse(future.done())
                        self.assertEqual(client.get(path,headers={'Authorization':'Bearer other'}).status_code,404)
                        self.assertEqual(client.post(path+'/reconcile',headers={'Authorization':'Bearer other'}).status_code,404)
                        self.assertEqual(client.post(path+'/reconcile',headers={'Authorization':'Bearer owner'}).status_code,409)
                        self.assertEqual(client.get('/api/v1/agent/tasks',params={'conversation_id':str(conversation_id)},headers={'Authorization':'Bearer other'}).json(),[])
                    finally: planning_release.set();release.set()
                    self.assertEqual(future.result(timeout=20).status_code,200)
                final=client.get(path,headers={'Authorization':'Bearer owner'}).json()
                self.assertEqual(final['status'],'completed')
                self.assertEqual(final['result']['response'],'Synthetic final response')
                self.assertEqual(final['result']['tools'][0]['status'],'completed')
                self.assertEqual(client.post(path+'/reconcile',headers={'Authorization':'Bearer owner'}).json()['status'],'completed')
        finally:
            planning_release.set();release.set()
            for dependency in (get_authenticated_identity,get_current_user,get_db_session):app.dependency_overrides.pop(dependency,None)

    def test_abandoned_tracking_reconciles_without_replay_and_fences_late_progress(self):
        with self.factory() as db:
            owner=User(name='Interrupted fixture',email=f'{uuid4()}@example.test');db.add(owner);db.flush()
            convo=Conversation(user_id=owner.id,title='Interrupted',status='open');db.add(convo);db.flush()
            task=Task(conversation_id=convo.id,title='Interrupted',description='Synthetic',status='running',priority='normal',result={'execution_tracking':TRACKING,'execution_status':'running','tools':[{'step_id':'completed','status':'completed'}]})
            legacy=Task(conversation_id=convo.id,title='Legacy',description='Synthetic',status='running',priority='normal')
            db.add_all([task,legacy]);db.commit()
            before=db.query(ToolExecution).filter_by(task_id=task.id).count()
            result=reconcile(db,owner.id,task.id)
            self.assertEqual(result.status,'interrupted')
            self.assertEqual(len(result.result['tools']),1)
            self.assertEqual(reconcile(db,owner.id,task.id).status,'interrupted')
            with self.assertRaises(HTTPException):persist_progress(db,result,{'execution_status':'running'})
            db.rollback()
            with self.assertRaises(HTTPException) as raised:reconcile(db,owner.id,legacy.id)
            self.assertEqual(raised.exception.status_code,409)
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task.id).count(),before)

    def test_summary_failure_preserves_plan_and_step_results(self):
        from app.api.routes.agent import chat
        from app.schemas import ChatRequest
        from app.services.gemini_service import GeminiUpstreamError
        with self.factory() as db:
            owner=User(name='Summary fixture',email=f'{uuid4()}@example.test');db.add(owner);db.commit()
            objective='Review this sales lead'
            plan={'objective':objective,'steps':[{'step_id':'lookup','agent':'sales','description':'Lookup','tool':'search_leads'}]}
            with patch('app.agents.planning.generate_response',return_value=('fixture',json.dumps(plan))), patch('app.api.routes.agent.generate_response',side_effect=GeminiUpstreamError('Safe upstream error')):
                with self.assertRaises(HTTPException) as failure:
                    chat(ChatRequest(message=objective,plan_with_gemini=True),db,owner)
                self.assertEqual(failure.exception.status_code,502)
            task=db.query(Task).join(Conversation).filter(Conversation.user_id==owner.id).one()
            self.assertEqual(task.status,'failed')
            self.assertEqual(task.result['tools'][0]['status'],'completed')
            self.assertEqual(task.result['planning']['steps'][0]['step_id'],'lookup')
            self.assertEqual(reconcile(db,owner.id,task.id).status,'failed')
