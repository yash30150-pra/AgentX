"""Controlled two-user HTTP isolation tests against guarded local PostgreSQL.

Both identities are synthetic, authentication is mocked, and no external
provider or Storage operation is called. This is not live Supabase verification.
"""
import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.core.authentication import AuthenticatedIdentity, get_authenticated_identity
from app.core.database import get_db_session, get_engine
from app.main import app
from app.models import Approval, Conversation, Document, Message, SandboxEmailDraft, SandboxExecutionJob, SandboxLead, SandboxOutbox, SandboxTicket, SandboxWorkflow, Task, ToolExecution, User
from app.services.approval_service import decide
from app.services.sandbox_job_service import run_one
from app.services.sandbox_workflow_service import create_email_workflow, create_support_workflow, create_workflow


@unittest.skipUnless(os.environ.get("AGENTX_ISOLATED_POSTGRES_TESTS") == "1", "Requires isolated PostgreSQL")
class BidirectionalIsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("APP_ENV") != "test":
            raise RuntimeError("Test mode is required")
        cls.engine=get_engine(); url=cls.engine.url
        if (url.host,url.port,url.database,url.username) != ("127.0.0.1",5433,"agentx_test","agentx_test"):
            raise RuntimeError("Unexpected database target")
        with cls.engine.connect() as connection:
            if tuple(connection.execute(text("select current_database(),current_user")).one()) != ("agentx_test","agentx_test"):
                raise RuntimeError("Unexpected connected database identity")
            if connection.execute(text("select version_num from alembic_version")).scalar_one() != "20261204_02":
                raise RuntimeError("Unexpected schema revision")
        cls.factory=sessionmaker(cls.engine,expire_on_commit=False)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        get_engine.cache_clear()

    def test_two_way_http_isolation_with_known_owned_business_records(self):
        subjects=[uuid4(),uuid4()]
        owned=[]
        with self.factory() as db:
            for i in range(2):
                user=User(name="Synthetic owner",email=f"{uuid4()}@example.test",supabase_subject=subjects[i])
                db.add(user); db.flush()
                conversation=Conversation(user_id=user.id,title=f"Private conversation {i}",status="open")
                db.add(conversation); db.flush()
                message=Message(conversation_id=conversation.id,role="user",content=f"Private message {i}",metadata_={})
                task=Task(conversation_id=conversation.id,title="Private task",description="Synthetic",status="pending",priority="normal")
                db.add_all([message,task]); db.flush()
                approval=Approval(task_id=task.id,action_type="synthetic",action_payload={"mode":"fixture"},status="pending")
                activity=ToolExecution(task_id=task.id,tool_name="synthetic",input_data={},output_data={},status="success")
                document=Document(user_id=user.id,storage_path=f"synthetic/{uuid4()}.pdf",original_filename="synthetic.pdf",content_type="application/pdf",size_bytes=1,checksum_sha256="a"*64,status="queued",metadata_={})
                ticket=SandboxTicket(user_id=user.id,title="Synthetic ticket",description="Synthetic issue",category="general",priority="normal",status="open")
                db.add_all([approval,activity,document,ticket]); db.commit()
                owned.append({"user":user.id,"conversation":conversation.id,"task":task.id,"approval":approval.id,"activity":activity.id,"document":document.id,"ticket":ticket.id})
        # Build real sandbox records using the same approved worker path used by
        # the application; all content and identities are synthetic.
        for i,record in enumerate(owned):
            with self.factory() as db:
                sales=create_workflow(db,record["user"],"Research a synthetic company",f"Isolation Company {i}")
                record["sales"]=sales.id; decide(db,sales.approval_id,True,record["user"])
            self.assertTrue(run_one(self.factory,workflow_id=record["sales"]))
            with self.factory() as db:
                lead=db.query(SandboxLead).filter_by(workflow_id=record["sales"],user_id=record["user"]).one(); record["lead"]=lead.id
                email=create_email_workflow(db,record["user"],record["sales"],f"recipient{i}@example.test")
                record["email"]=email.id; record["email_approval"]=email.approval_id
                decide(db,email.approval_id,True,record["user"])
            self.assertTrue(run_one(self.factory,workflow_id=record["email"]))
            with self.factory() as db:
                draft=db.query(SandboxEmailDraft).filter_by(workflow_id=record["email"],user_id=record["user"]).one()
                outbox=db.query(SandboxOutbox).filter_by(workflow_id=record["email"],user_id=record["user"]).one()
                record["draft"]=draft.id; record["outbox"]=outbox.id
                support=create_support_workflow(db,record["user"],record["ticket"])
                record["support"]=support.id; record["support_approval"]=support.approval_id

        def fake_provider(authorization: str = Header(default="")):
            identities={"Bearer synthetic-a":subjects[0],"Bearer synthetic-b":subjects[1]}
            if authorization not in identities: raise HTTPException(401,"Invalid authentication")
            return AuthenticatedIdentity(identities[authorization],"ignored@example.test")
        def fake_db():
            with self.factory() as db: yield db
        app.dependency_overrides[get_authenticated_identity]=fake_provider
        app.dependency_overrides[get_db_session]=fake_db
        try:
            with patch("app.api.routes.sandbox_workflows.get_settings",return_value=SimpleNamespace(sandbox_workflows_enabled=True)):
                with TestClient(app) as client:
                    for index in range(2):
                        own,foreign=owned[index],owned[1-index]
                        headers={"Authorization":"Bearer synthetic-a" if index==0 else "Bearer synthetic-b"}
                        with self.subTest(identity=index):
                            # Own records are visible; list results exclude the
                            # other owner's known records rather than merely
                            # testing an empty account.
                            self.assertEqual(client.get(f"/api/v1/conversations/{own['conversation']}",headers=headers).status_code,200)
                            self.assertEqual(client.get(f"/api/v1/conversations/{foreign['conversation']}",headers=headers).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/conversations/{foreign['conversation']}/messages",headers=headers).status_code,404)
                            tasks=client.get("/api/v1/agent/tasks?limit=100",headers=headers).json()
                            self.assertIn(str(own["task"]),{x["id"] for x in tasks})
                            self.assertNotIn(str(foreign["task"]),{x["id"] for x in tasks})
                            queue=client.get("/api/v1/sandbox/queue",headers=headers)
                            self.assertEqual(queue.status_code,200)
                            self.assertEqual(queue.json()["completed"],2)
                            self.assertEqual(queue.json()["worker_status"],"not_observed")
                            self.assertEqual(client.get(f"/api/v1/documents/{own['document']}",headers=headers).status_code,200)
                            self.assertEqual(client.get(f"/api/v1/documents/{foreign['document']}",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/documents/{foreign['document']}/process",headers=headers).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/activity/{own['activity']}",headers=headers).status_code,200)
                            self.assertEqual(client.get(f"/api/v1/activity/{foreign['activity']}",headers=headers).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/approvals/{foreign['approval']}",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/approvals/{foreign['approval']}/approve",headers=headers,json={}).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/approvals/{foreign['support_approval']}/reject",headers=headers,json={}).status_code,404)
                            self.assertEqual(client.post("/api/v1/agent/chat",headers=headers,json={"conversation_id":str(foreign["conversation"]),"message":"Synthetic query","use_knowledge":True}).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/sandbox/leads/{own['lead']}",headers=headers).status_code,200)
                            self.assertEqual(client.get(f"/api/v1/sandbox/leads/{foreign['lead']}",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/leads/{foreign['lead']}/update-proposal",headers=headers,json={"notes":"Unauthorized"}).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/sandbox/tickets/{own['ticket']}",headers=headers).status_code,200)
                            self.assertEqual(client.get(f"/api/v1/sandbox/tickets/{foreign['ticket']}",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/tickets/{foreign['ticket']}/resolution",headers=headers,json={"response":"Unauthorized"}).status_code,404)
                            own_email=client.get(f"/api/v1/sandbox/workflows/{own['email']}",headers=headers)
                            self.assertEqual(own_email.status_code,200)
                            self.assertEqual(own_email.json()["draft"]["id"],str(own["draft"]))
                            self.assertEqual(own_email.json()["outbox"]["id"],str(own["outbox"]))
                            self.assertEqual(client.get(f"/api/v1/sandbox/workflows/{foreign['email']}",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/workflows/{foreign['sales']}/email-draft",headers=headers,json={"recipient":"intruder@example.test"}).status_code,404)
                            self.assertEqual(client.get(f"/api/v1/sandbox/workflows/{foreign['support']}",headers=headers).status_code,404)
                            checkpoint=client.get(f"/api/v1/sandbox/workflows/{own['support']}/checkpoint-status",headers=headers)
                            self.assertEqual(checkpoint.status_code,200)
                            self.assertEqual(checkpoint.json()["checkpoint_status"],"present")
                            self.assertEqual(client.get(f"/api/v1/sandbox/workflows/{foreign['support']}/checkpoint-status",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/workflows/{foreign['support']}/cancel-missing-checkpoint",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/workflows/{foreign['support']}/resume",headers=headers).status_code,404)
                            self.assertEqual(client.post(f"/api/v1/sandbox/workflows/{foreign['support']}/cancel",headers=headers).status_code,404)
            with self.factory() as db:
                for record in owned:
                    self.assertEqual(db.get(Approval,record["approval"]).status,"pending")
                    self.assertEqual(db.get(Approval,record["support_approval"]).status,"pending")
                    self.assertEqual(db.get(SandboxTicket,record["ticket"]).status,"open")
                    self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=record["support"]).count(),0)
                    self.assertEqual(db.query(SandboxOutbox).filter_by(workflow_id=record["email"]).count(),1)
                    self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=record["sales"]).count(),1)
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__": unittest.main()
