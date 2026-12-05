"""Recovery checks against the explicitly approved isolated PostgreSQL target."""
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from uuid import uuid4
from types import SimpleNamespace

from fastapi import Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.database import get_engine
from app.core.authentication import get_authenticated_identity, get_current_user
from app.core.database import get_db_session
from app.main import app
from app.models import Approval, Conversation, SandboxExecutionJob, SandboxLead, SandboxWorkflow, Task, ToolExecution, User
from app.services.approval_service import decide
from app.services.sandbox_job_service import claim_job, run_one
from app.services.sandbox_workflow_service import action_digest, cancel_missing_checkpoint, checkpoint_presence, create_workflow, resume_workflow


@unittest.skipUnless(os.environ.get("AGENTX_ISOLATED_POSTGRES_TESTS") == "1", "Requires isolated PostgreSQL")
class CheckpointRecoveryTests(unittest.TestCase):
    def test_expired_approval_fails_once_and_transient_failure_has_bounded_retries(self):
        owner,workflow_id,task_id=self.make_legacy_approved()
        with self.factory() as db:
            flow=db.get(SandboxWorkflow,workflow_id)
            flow.approval_expires_at=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
        with self.assertLogs('app.services.sandbox_job_service',level='WARNING') as logs:
            self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        self.assertIn('http_status=409',logs.output[0]);self.assertIn('category=approval_expired',logs.output[0])
        self.assertIn('attempt=1',logs.output[0]);self.assertIn('job_id=',logs.output[0])
        self.assertFalse(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one()
            self.assertEqual((job.status,job.attempts,job.error_code),('failed',1,'approval_expired'))
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=task_id).count(),0)
        owner,workflow_id,task_id=self.make_legacy_approved()
        with patch('app.services.sandbox_job_service.resume_workflow',side_effect=HTTPException(503,'private sensitive detail')):
            for attempt in range(1,4):
                with self.assertLogs('app.services.sandbox_job_service',level='WARNING') as logs:run_one(self.factory,workflow_id=workflow_id)
                self.assertNotIn('private',str(logs.output))
                with self.factory() as db:
                    job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one()
                    self.assertEqual(job.attempts,attempt)
                    self.assertEqual(job.status,'pending' if attempt<3 else 'failed')
                    if attempt<3:
                        self.assertGreater(job.next_attempt_at,datetime.now(timezone.utc))
                        job.next_attempt_at=datetime.now(timezone.utc)-timedelta(seconds=1);db.commit()
        self.assertFalse(run_one(self.factory,workflow_id=workflow_id))
    def test_cleanup_lock_contention_aborts_without_deleting(self):
        from sqlalchemy.exc import OperationalError
        from app.services.checkpoint_cleanup_service import clean_isolated_orphans
        from app.graph.sandbox_checkpoints import checkpoint_saver
        from app.graph.sandbox_sales import build_graph
        identity=uuid4()
        with checkpoint_saver() as saver:
            build_graph(saver).invoke({'objective':'Contention fixture','company':'Fixture'}, {'configurable':{'thread_id':str(identity)}})
        try:
            with self.engine.begin() as blocker:
                blocker.execute(text('LOCK TABLE agentx_checkpoints.checkpoints IN ROW EXCLUSIVE MODE'))
                with self.assertRaises(OperationalError) as failure:
                    clean_isolated_orphans(self.engine,apply=True,thread_ids=[identity])
                self.assertEqual(failure.exception.orig.sqlstate,'55P03')
            with checkpoint_saver() as saver:
                self.assertIsNotNone(saver.get_tuple({'configurable':{'thread_id':str(identity)}}))
            self.assertEqual(clean_isolated_orphans(self.engine,thread_ids=[identity])['eligible_threads'],0)
        finally:
            with checkpoint_saver() as saver: saver.delete_thread(str(identity))
    def test_cleanup_against_postgres_preserves_owned_and_recent_threads(self):
        from app.services.checkpoint_cleanup_service import clean_isolated_orphans
        from app.graph.sandbox_checkpoints import checkpoint_saver
        from app.graph.sandbox_sales import build_graph
        old, recent = uuid4(), uuid4()
        owner, owned, _ = self.make_legacy_approved()
        for identity in (old,recent,owned):
            with checkpoint_saver() as saver:
                build_graph(saver).invoke({'objective':'Synthetic cleanup','company':'Fixture'}, {'configurable':{'thread_id':str(identity)}})
        try:
            with self.engine.begin() as conn:
                conn.execute(text("UPDATE agentx_checkpoints.checkpoints SET checkpoint=jsonb_set(checkpoint,'{ts}',to_jsonb(CAST(:timestamp AS text))) WHERE thread_id IN (:old,:owned)"),{'timestamp':(datetime.now(timezone.utc)-timedelta(days=2)).isoformat(),'old':str(old),'owned':str(owned)})
            dry=clean_isolated_orphans(self.engine)
            self.assertEqual(dry['deleted_threads'],0)
            # Scope the exercise to these synthetic rows. Existing orphan
            # candidates must never be deleted as a side effect of this test.
            result=clean_isolated_orphans(self.engine,apply=True,thread_ids=[old,recent,owned])
            self.assertEqual(result['deleted_threads'],1)
            with checkpoint_saver() as saver:
                self.assertIsNone(saver.get_tuple({'configurable':{'thread_id':str(old)}}))
                self.assertIsNotNone(saver.get_tuple({'configurable':{'thread_id':str(recent)}}))
                self.assertIsNotNone(saver.get_tuple({'configurable':{'thread_id':str(owned)}}))
        finally:
            with checkpoint_saver() as saver:
                for identity in (old,recent,owned): saver.delete_thread(str(identity))
    @classmethod
    def setUpClass(cls):
        if os.environ.get("APP_ENV") != "test": raise RuntimeError("Test mode required")
        engine=get_engine(); cls.engine=engine; url=engine.url
        if (url.host,url.port,url.database,url.username)!=("127.0.0.1",5433,"agentx_test","agentx_test"):
            raise RuntimeError("Unexpected test database")
        with engine.connect() as conn:
            if tuple(conn.execute(text("select current_database(),current_user")).one()) != ("agentx_test","agentx_test"):
                raise RuntimeError("Unexpected test database identity")
            if conn.execute(text("select version_num from alembic_version")).scalar_one() != "20261204_02":
                raise RuntimeError("Unexpected schema revision")
        cls.factory=sessionmaker(engine,expire_on_commit=False)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        get_engine.cache_clear()

    def make_legacy_approved(self, action_type="sandbox_create_crm_lead"):
        with self.factory() as db:
            owner=User(name="Recovery owner",email=f"{uuid4()}@example.test"); db.add(owner); db.flush()
            conversation=Conversation(user_id=owner.id,title="Synthetic recovery",status="open"); db.add(conversation); db.flush()
            task=Task(conversation_id=conversation.id,title="Synthetic recovery",description="Synthetic",status="awaiting_execution",priority="normal"); db.add(task); db.flush()
            action={"operation_id":str(uuid4()),"company":"Legacy synthetic","notes":"Synthetic","mode":"SANDBOX"}
            approval=Approval(task_id=task.id,action_type=action_type,action_payload=action,status="approved",approved_by=str(owner.id)); db.add(approval); db.flush()
            workflow=SandboxWorkflow(user_id=owner.id,task_id=task.id,approval_id=approval.id,objective="Synthetic recovery",status="awaiting_approval",plan=[],action_hash=action_digest(action),approval_expires_at=datetime.now(timezone.utc)+timedelta(hours=1)); db.add(workflow); db.flush()
            db.add(SandboxExecutionJob(user_id=owner.id,workflow_id=workflow.id,status="pending")); db.commit()
            return owner.id,workflow.id,task.id

    def test_initial_checkpoint_rolls_back_with_failed_workflow_commit(self):
        owner, _, _ = self.make_legacy_approved()
        workflow_id = uuid4()
        visible_before_rollback = []
        with self.factory() as db:
            def fail_commit():
                count = db.scalar(text("SELECT count(*) FROM agentx_checkpoints.checkpoints WHERE thread_id=:id"), {"id":str(workflow_id)})
                visible_before_rollback.append(count)
                raise RuntimeError("Synthetic persistence failure")
            with patch("app.services.sandbox_workflow_service.uuid4", side_effect=[workflow_id,uuid4()]), patch.object(db,"commit",side_effect=fail_commit) as commit:
                with self.assertRaises(HTTPException):
                    create_workflow(db,owner,"Review a synthetic lead","Rollback fixture")
                commit.assert_called_once()
                self.assertGreater(visible_before_rollback[0], 0)
        with self.factory() as db:
            self.assertIsNone(db.get(SandboxWorkflow,workflow_id))
            for table in ("checkpoints","checkpoint_writes","checkpoint_blobs"):
                self.assertEqual(db.scalar(text(f"SELECT count(*) FROM agentx_checkpoints.{table} WHERE thread_id=:id"), {"id":str(workflow_id)}),0)

    def test_missing_legacy_checkpoint_cancel_fences_worker_and_preserves_rows(self):
        owner,workflow_id,task_id=self.make_legacy_approved()
        with self.factory() as db:
            self.assertEqual(checkpoint_presence(db,owner,workflow_id),"missing")
            with self.assertRaises(HTTPException) as denied: checkpoint_presence(db,uuid4(),workflow_id)
            self.assertEqual(denied.exception.status_code,404)
        with self.factory() as db: claim=claim_job(db,workflow_id=workflow_id)
        with self.factory() as db:
            self.assertEqual(cancel_missing_checkpoint(db,owner,workflow_id).status,"cancelled")
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"cancelled")
            self.assertIsNotNone(db.get(Task,task_id))
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
        with self.factory() as db:
            with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id,claim=(claim[0],claim[3]))

    def test_existing_checkpoint_blocks_missing_recovery(self):
        with self.factory() as db:
            user=User(name="Checkpoint owner",email=f"{uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic research","Recovery checkpoint company"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
            self.assertEqual(checkpoint_presence(db,owner,workflow_id),"present")
            with self.assertRaises(HTTPException) as conflict: cancel_missing_checkpoint(db,owner,workflow_id)
            self.assertEqual(conflict.exception.status_code,409)
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"pending")

    def test_checkpoint_failure_is_unavailable_not_missing(self):
        owner,workflow_id,_=self.make_legacy_approved()
        with self.factory() as db, patch("app.services.sandbox_workflow_service.checkpoint_saver",side_effect=RuntimeError("sensitive text")):
            with self.assertRaises(HTTPException) as unavailable: cancel_missing_checkpoint(db,owner,workflow_id)
            self.assertEqual(unavailable.exception.status_code,503)
            self.assertNotIn("sensitive",str(unavailable.exception.detail))
        with self.factory() as db:
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"pending")

    def test_uncertain_existing_record_updates_require_manual_review(self):
        owner,workflow_id,_=self.make_legacy_approved("sandbox_update_crm_lead")
        with self.factory() as db:
            with self.assertRaises(HTTPException) as conflict: cancel_missing_checkpoint(db,owner,workflow_id)
            self.assertEqual(conflict.exception.status_code,409)
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"pending")

    def test_existing_execution_or_business_evidence_blocks_cancellation(self):
        owner,workflow_id,task_id=self.make_legacy_approved()
        with self.factory() as db:
            db.add(ToolExecution(task_id=task_id,tool_name="legacy",input_data={},output_data={},status="failed")); db.commit()
            with self.assertRaises(HTTPException) as conflict: cancel_missing_checkpoint(db,owner,workflow_id)
            self.assertEqual(conflict.exception.status_code,409)
        second_owner,second_id,_=self.make_legacy_approved()
        with self.factory() as db:
            db.add(SandboxLead(user_id=second_owner,workflow_id=second_id,company=f"Evidence {uuid4()}",notes="synthetic")); db.commit()
            with self.assertRaises(HTTPException) as conflict: cancel_missing_checkpoint(db,second_owner,second_id)
            self.assertEqual(conflict.exception.status_code,409)
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=second_id).one().status,"pending")

    def test_completed_execution_cannot_be_relabelled_cancelled(self):
        with self.factory() as db:
            user=User(name="Completed owner",email=f"{uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic research","Completed checkpoint company"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            with self.assertRaises(HTTPException) as conflict: cancel_missing_checkpoint(db,owner,workflow_id)
            self.assertEqual(conflict.exception.status_code,409)
            self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),1)

    def test_http_recovery_requires_authentication_and_owner(self):
        owner,workflow_id,_=self.make_legacy_approved(); other=uuid4()
        path=f"/api/v1/sandbox/workflows/{workflow_id}"
        with TestClient(app) as client:
            self.assertEqual(client.get(path+"/checkpoint-status").status_code,401)
            self.assertEqual(client.post(path+"/cancel-missing-checkpoint").status_code,401)
        def db_dependency():
            with self.factory() as db: yield db
        def user_dependency(authorization: str = Header(default="")):
            if authorization not in ("Bearer owner","Bearer other"): raise HTTPException(401)
            return SimpleNamespace(id=owner if authorization == "Bearer owner" else other)
        app.dependency_overrides[get_db_session]=db_dependency
        app.dependency_overrides[get_current_user]=user_dependency
        app.dependency_overrides[get_authenticated_identity]=lambda: SimpleNamespace(subject=uuid4())
        try:
            with patch("app.api.routes.sandbox_workflows.get_settings",return_value=SimpleNamespace(sandbox_workflows_enabled=True)),TestClient(app) as client:
                own={"Authorization":"Bearer owner"}; foreign={"Authorization":"Bearer other"}
                self.assertEqual(client.get(path+"/checkpoint-status",headers=foreign).status_code,404)
                self.assertEqual(client.post(path+"/cancel-missing-checkpoint",headers=foreign).status_code,404)
                self.assertEqual(client.get(path+"/checkpoint-status",headers=own).json()["checkpoint_status"],"missing")
                response=client.post(path+"/cancel-missing-checkpoint",headers=own)
                self.assertEqual(response.status_code,200,response.text)
                self.assertEqual(response.json()["status"],"cancelled")
            with self.factory() as db:
                self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"cancelled")
                self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__": unittest.main()
