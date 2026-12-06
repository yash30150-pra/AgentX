"""Synthetic-only operational acceptance on guarded isolated PostgreSQL."""
import os
import unittest
from datetime import datetime,timedelta,timezone
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text,delete
from sqlalchemy.orm import sessionmaker
from app.core.authentication import get_authenticated_identity,get_current_user
from app.core.database import get_engine,get_db_session
from app.core.config import get_settings
from app.main import app
from app.models import User,Task,Approval,Conversation,ToolExecution,SandboxWorkflow,SandboxExecutionJob,SandboxLead
from app.services.approval_service import decide
from app.services.sandbox_workflow_service import create_workflow,resume_workflow,action_digest,cancel_missing_checkpoint
from app.services.sandbox_job_service import run_one,claim_job
from app.services.sandbox_reconciliation_service import reconcile_workflow
from app.services.worker_health_service import advertise_worker,observed_worker_status
from app.services.operational_health_service import readiness
from app.graph.sandbox_checkpoints import checkpoint_saver


@unittest.skipUnless(os.environ.get('AGENTX_ISOLATED_POSTGRES_TESTS')=='1','Requires guarded isolated PostgreSQL')
class BackendOperationsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine=get_engine();url=cls.engine.url
        if os.environ.get('APP_ENV')!='test' or (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
            raise RuntimeError('Unexpected test database')
        with cls.engine.connect() as c:
            if tuple(c.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):raise RuntimeError('Unexpected database identity')
        cls.factory=sessionmaker(cls.engine,expire_on_commit=False)
    @classmethod
    def tearDownClass(cls):cls.engine.dispose()
    def setUp(self):
        self.flows=[]
        with self.factory() as db:
            owner=User(name='Operational acceptance',email=f'{uuid4()}@example.test');db.add(owner);db.commit();self.owner=owner.id
    def tearDown(self):
        app.dependency_overrides.clear()
        with checkpoint_saver() as saver:
            for identity in self.flows:saver.delete_thread(str(identity))
        with self.factory() as db:
            # These users/workflows belong solely to this fixture. No historical jobs are touched.
            ids=[x[0] for x in db.query(Task.id).join(Conversation).filter(Conversation.user_id==self.owner)]
            db.query(ToolExecution).filter(ToolExecution.task_id.in_(ids)).delete(synchronize_session=False)
            db.execute(delete(Task).where(Task.id.in_(ids)))
            db.execute(delete(Conversation).where(Conversation.user_id==self.owner))
            db.execute(delete(User).where(User.id==self.owner));db.commit()
    def flow(self,*,approve=True):
        with self.factory() as db:
            flow=create_workflow(db,self.owner,'Synthetic operational fixture','Fixture '+str(uuid4()))
            self.flows.append(flow.id)
            if approve:decide(db,flow.approval_id,True,self.owner)
            return flow.id,flow.task_id,flow.approval_id
    def job(self,db,identity):return db.query(SandboxExecutionJob).filter_by(workflow_id=identity).one()

    def test_terminal_worker_failure_aligns_states_and_blocks_manual_replay(self):
        identity,task_id,_=self.flow()
        with patch('app.services.sandbox_job_service.resume_workflow',side_effect=HTTPException(409,'Sandbox action no longer matches the approved record.')):
            self.assertTrue(run_one(self.factory,workflow_id=identity))
        with self.factory() as db:
            self.assertEqual(db.get(Task,task_id).status,'failed');self.assertEqual(db.get(SandboxWorkflow,identity).status,'failed')
            with self.assertRaises(HTTPException):resume_workflow(db,self.owner,identity)
            db.rollback();self.assertEqual(db.query(ToolExecution).filter_by(task_id=task_id).count(),0)
        self.assertFalse(run_one(self.factory,workflow_id=identity))
        missing,missing_task,_=self.flow()
        with checkpoint_saver() as saver:saver.delete_thread(str(missing))
        run_one(self.factory,workflow_id=missing)
        with self.factory() as db:
            self.assertEqual(self.job(db,missing).error_code,'checkpoint_unavailable')
            self.assertEqual(cancel_missing_checkpoint(db,self.owner,missing).status,'cancelled')
            self.assertEqual(db.get(Task,missing_task).status,'cancelled')
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=missing_task).count(),0)

    def test_expired_approval_and_exhausted_lease_have_accurate_terminal_states(self):
        for mode in ('approval','attempts'):
            identity,task_id,_=self.flow()
            with self.factory() as db:
                flow=db.get(SandboxWorkflow,identity);job=self.job(db,identity)
                if mode=='approval':flow.approval_expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
                else:job.status='processing';job.attempts=3;job.lease_expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
                db.commit()
            run_one(self.factory,workflow_id=identity)
            with self.factory() as db:
                expected='expired' if mode=='approval' else 'failed'
                self.assertEqual(db.get(Task,task_id).status,expected);self.assertEqual(db.get(SandboxWorkflow,identity).status,expected)
                self.assertEqual(self.job(db,identity).status,'failed')

    def test_verified_completed_lagging_job_reconciles_without_business_replay(self):
        identity,task_id,_=self.flow()
        self.assertTrue(run_one(self.factory,workflow_id=identity))
        with self.factory() as db:
            job=self.job(db,identity);job.status='failed';job.error_code='execution_failed';db.commit()
            with patch('app.services.sandbox_workflow_service.execute_tool') as tool:
                result=reconcile_workflow(db,self.owner,identity)
            self.assertEqual(result['reconciliation'],'verified_completed');tool.assert_not_called()
            self.assertEqual(self.job(db,identity).status,'completed')
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=identity).count(),1)
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task_id).count(),1)

    def test_uncertain_orphan_evidence_requires_review_and_is_not_replayed(self):
        identity,task_id,_=self.flow()
        with self.factory() as db:
            job=self.job(db,identity);job.status='failed'
            db.add(ToolExecution(task_id=task_id,tool_name='synthetic_uncertain_execution',input_data={},status='running'));db.commit()
            with patch('app.services.sandbox_workflow_service.execute_tool') as tool:result=reconcile_workflow(db,self.owner,identity)
            self.assertEqual(result['reconciliation'],'manual_review');self.assertFalse(result['replayed']);tool.assert_not_called()
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task_id).one().status,'interrupted')
            self.assertEqual(db.get(Task,task_id).status,'review_required')
            self.assertEqual(db.get(Task,task_id).result['execution'],'outcome_unverified')
        identity,task_id,_=self.flow()
        with self.factory() as db:
            db.add(SandboxLead(user_id=self.owner,workflow_id=identity,company='Uncertain fixture '+str(uuid4()),notes='Synthetic orphaned business row'))
            db.commit()
            result=reconcile_workflow(db,self.owner,identity)
            self.assertEqual(result['reconciliation'],'manual_review')
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task_id).count(),0)

    def test_rejected_approval_and_missing_job_reconcile_without_enqueuing(self):
        identity,task_id,approval_id=self.flow(approve=False)
        with self.factory() as db:
            decide(db,approval_id,False,self.owner,'Not authorized')
            self.assertEqual(db.get(SandboxWorkflow,identity).status,'rejected')
            self.assertEqual(reconcile_workflow(db,self.owner,identity)['reconciliation'],'rejected')
        identity,task_id,_=self.flow()
        with self.factory() as db:
            db.delete(self.job(db,identity));db.commit()
            result=reconcile_workflow(db,self.owner,identity)
            self.assertEqual(result['reconciliation'],'manual_review')
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=identity).count(),0)
        identity,task_id,approval_id=self.flow(approve=False)
        with self.factory() as db:
            db.get(SandboxWorkflow,identity).approval_expires_at=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
            self.assertEqual(reconcile_workflow(db,self.owner,identity)['reconciliation'],'expired')
            self.assertEqual(db.get(Approval,approval_id).status,'expired')

    def test_active_uncertain_and_locked_jobs_reject_reconciliation(self):
        identity,_,_=self.flow()
        with self.factory() as db:claim_job(db,workflow_id=identity)
        with self.factory() as db:
            with self.assertRaises(HTTPException) as error:reconcile_workflow(db,self.owner,identity)
            self.assertEqual(error.exception.status_code,409)
            self.job(db,identity).lease_expires_at=None;db.commit()
            with self.assertRaises(HTTPException) as error:reconcile_workflow(db,self.owner,identity)
            self.assertEqual(error.exception.status_code,409)
        with self.factory() as blocker:
            self.job(blocker,identity)
            blocker.query(SandboxExecutionJob).filter_by(workflow_id=identity).with_for_update().one()
            with self.factory() as db:
                with self.assertRaises(HTTPException) as error:reconcile_workflow(db,self.owner,identity)
                self.assertEqual(error.exception.status_code,409)

    def test_http_reconciliation_is_owner_scoped_and_health_is_observed(self):
        identity,_,_=self.flow()
        def session():
            with self.factory() as db:yield db
        app.dependency_overrides[get_db_session]=session
        app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id=uuid4())
        app.dependency_overrides[get_authenticated_identity]=lambda:SimpleNamespace(id=uuid4())
        with patch('app.api.routes.sandbox_workflows.get_settings',return_value=SimpleNamespace(sandbox_workflows_enabled=True)),TestClient(app) as client:
            self.assertEqual(client.post(f'/api/v1/sandbox/workflows/{identity}/reconcile').status_code,404)
            app.dependency_overrides[get_current_user]=lambda:SimpleNamespace(id=self.owner)
            app.dependency_overrides.pop(get_authenticated_identity)
            self.assertEqual(client.post(f'/api/v1/sandbox/workflows/{identity}/reconcile').status_code,401)

    def test_worker_connection_marker_and_checkpoint_readiness_never_start_worker(self):
        self.assertEqual(observed_worker_status(self.engine),'not_observed')
        settings=get_settings().model_copy(update={'sandbox_workflows_enabled':True})
        with patch('app.services.operational_health_service.get_settings',return_value=settings):
            self.assertEqual(readiness()['status'],'not_ready')
            with advertise_worker(self.engine):
                self.assertEqual(observed_worker_status(self.engine),'connection_observed')
                result=readiness();self.assertEqual(result['checkpoints'],'compatible');self.assertEqual(result['status'],'ready')
            self.assertEqual(observed_worker_status(self.engine),'not_observed')
        with patch('app.services.operational_health_service.get_engine',return_value=None):
            self.assertEqual(readiness()['status'],'not_ready')
