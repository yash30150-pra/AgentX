"""Offline HTTP checks; no configured external service is contacted."""
import unittest
from uuid import uuid4

from fastapi import Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.authentication import AuthenticatedIdentity, get_authenticated_identity
from app.core.database import get_db_session
from app.main import app
from app.models import User, Agent, Conversation, Message, Task, Approval, ToolExecution, Document


@compiles(JSONB, "sqlite")
def _sqlite_jsonb(_type, _compiler, **_kwargs):
    return "JSON"


class HttpAuthenticationTests(unittest.TestCase):
    def test_public_health_and_all_protected_routes_reject_missing_token(self):
        identifier = str(uuid4())
        requests = [
            ("GET", "/api/v1/agents"), ("GET", f"/api/v1/agents/{identifier}"),
            ("POST", "/api/v1/ai/test"),
            ("GET", "/api/v1/conversations"), ("POST", "/api/v1/conversations"),
            ("GET", f"/api/v1/conversations/{identifier}"),
            ("GET", f"/api/v1/conversations/{identifier}/messages"),
            ("POST", "/api/v1/agent/chat"), ("POST", "/api/v1/agent/run"),
            ("GET", "/api/v1/agent/tasks"), ("GET", "/api/v1/approvals"),
            ("GET", f"/api/v1/approvals/{identifier}"),
            ("POST", f"/api/v1/approvals/{identifier}/approve"),
            ("POST", f"/api/v1/approvals/{identifier}/reject"),
            ("GET", "/api/v1/activity"), ("GET", f"/api/v1/activity/{identifier}"),
            ("GET", "/api/v1/documents"), ("POST", "/api/v1/documents"),
            ("GET", f"/api/v1/documents/{identifier}"),
            ("DELETE", f"/api/v1/documents/{identifier}"),
            ("POST", f"/api/v1/documents/{identifier}/process"),
            ("GET", "/api/v1/sandbox/workflows"), ("POST", "/api/v1/sandbox/workflows"),
            ("GET", "/api/v1/sandbox/queue"),
            ("GET", f"/api/v1/sandbox/workflows/{identifier}"), ("POST", f"/api/v1/sandbox/workflows/{identifier}/resume"), ("POST", f"/api/v1/sandbox/workflows/{identifier}/cancel"),
            ("GET", f"/api/v1/sandbox/workflows/{identifier}/checkpoint-status"), ("POST", f"/api/v1/sandbox/workflows/{identifier}/cancel-missing-checkpoint"),
            ("POST", f"/api/v1/sandbox/workflows/{identifier}/email-draft"),
            ("GET", "/api/v1/sandbox/leads"), ("GET", f"/api/v1/sandbox/leads/{identifier}"),
            ("POST", f"/api/v1/sandbox/leads/{identifier}/update-proposal"),
            ("GET", "/api/v1/sandbox/tickets"), ("POST", "/api/v1/sandbox/tickets"), ("GET", f"/api/v1/sandbox/tickets/{identifier}"), ("POST", f"/api/v1/sandbox/tickets/{identifier}/escalation"),
            ("GET", "/api/v1/sandbox/queue"),
            ("POST", f"/api/v1/sandbox/tickets/{identifier}/resolution"),
        ]
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/v1/health").status_code, 200)
            for method, path in requests:
                with self.subTest(method=method, path=path):
                    self.assertEqual(client.request(method, path).status_code, 401)

    def test_two_user_http_routes_enforce_ownership(self):
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        tables = [User.__table__, Agent.__table__, Conversation.__table__, Message.__table__, Task.__table__, Approval.__table__, ToolExecution.__table__, Document.__table__]
        for table in tables:
            table.create(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)
        subject_a, subject_b = uuid4(), uuid4()
        user_a, user_b = uuid4(), uuid4()
        conversation_b, task_b, approval_b = uuid4(), uuid4(), uuid4()
        document_b = uuid4()
        with factory() as db:
            db.add_all([User(id=user_a, supabase_subject=subject_a, name="A", email="a@example.test"), User(id=user_b, supabase_subject=subject_b, name="B", email="b@example.test")])
            db.add(Conversation(id=conversation_b, user_id=user_b, title="Private", status="open"))
            db.add(Task(id=task_b, conversation_id=conversation_b, title="Private", description="Private", status="pending", priority="normal"))
            db.add(Approval(id=approval_b, task_id=task_b, action_type="mock", action_payload={}, status="pending"))
            db.add(Message(conversation_id=conversation_b, role="user", content="Private"))
            db.add(Document(id=document_b, user_id=user_b, storage_path="private/test.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a" * 64, status="queued", metadata_={}))
            db.commit()

        def fake_provider(authorization: str = Header(default="")):
            identities = {"Bearer test-a": subject_a, "Bearer test-b": subject_b}
            if authorization not in identities:
                raise HTTPException(401, "Invalid authentication")
            return AuthenticatedIdentity(identities[authorization], "ignored@example.test")

        def fake_db():
            with factory() as db:
                yield db

        app.dependency_overrides[get_authenticated_identity] = fake_provider
        app.dependency_overrides[get_db_session] = fake_db
        try:
            with TestClient(app) as client:
                a, b = {"Authorization": "Bearer test-a"}, {"Authorization": "Bearer test-b"}
                self.assertEqual(client.get("/api/v1/conversations", headers=a).json(), [])
                self.assertEqual(len(client.get("/api/v1/conversations", headers=b).json()), 1)
                self.assertEqual(client.get(f"/api/v1/conversations/{conversation_b}", headers=a).status_code, 404)
                self.assertEqual(client.get(f"/api/v1/conversations/{conversation_b}/messages", headers=a).status_code, 404)
                self.assertEqual(client.get(f"/api/v1/conversations/{conversation_b}/messages", headers=b).status_code, 200)
                self.assertEqual(client.get("/api/v1/agent/tasks", headers=a).json(), [])
                self.assertEqual(client.get("/api/v1/approvals", headers=a).json(), [])
                self.assertEqual(client.get("/api/v1/documents", headers=a).json(), [])
                self.assertEqual(client.get(f"/api/v1/documents/{document_b}", headers=a).status_code, 404)
                self.assertEqual(client.get(f"/api/v1/documents/{document_b}", headers=b).status_code, 200)
                self.assertEqual(client.post(f"/api/v1/documents/{document_b}/process", headers=a).status_code, 404)
                response = client.post(f"/api/v1/approvals/{approval_b}/approve", headers=a, json={"approved_by": str(user_b)})
                self.assertEqual(response.status_code, 404)
                response = client.post("/api/v1/agent/chat", headers=a, json={"conversation_id": str(conversation_b), "message": "hello"})
                self.assertEqual(response.status_code, 404)
                self.assertEqual(client.get(f"/api/v1/approvals/{approval_b}", headers=b).status_code, 200)
            with factory() as db:
                self.assertEqual(db.get(Approval, approval_b).status, "pending")
                self.assertEqual(db.get(Task, task_b).status, "pending")
            with TestClient(app) as client:
                response = client.post(f"/api/v1/approvals/{approval_b}/approve", headers=b, json={"approved_by": str(user_a)})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["approved_by"], str(user_b))
                self.assertEqual(client.post(f"/api/v1/approvals/{approval_b}/reject", headers=b, json={}).status_code, 409)
        finally:
            app.dependency_overrides.clear()
            engine.dispose()


if __name__ == "__main__": unittest.main()
