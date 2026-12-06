"""Opt-in PostgreSQL integration tests; refuses any non-local test target."""
import os
import hashlib
import threading
import unittest
import uuid
import subprocess
import sys
import json
import socket
import time
import secrets
import httpx
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi import Header, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import event, text, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.core.authentication import AuthenticatedIdentity, get_authenticated_identity, get_current_user
from app.core.database import get_db_session, get_engine
from app.main import app
from app.models import Approval, Conversation, Document, DocumentChunk, Message, Task, ToolExecution, User, SandboxEmailDraft, SandboxOutbox, SandboxTicket, SandboxWorkflow, SandboxLead, SandboxExecutionJob
from app.services.approval_service import decide
from app.services.document_chunking_service import DocumentTextChunk
from app.services.document_processing_service import DocumentProcessingError, _claim_document_for_processing, _mark_document_failed, _persist_processed_chunks, process_document
from app.services.embedding_service import ChunkEmbedding
from app.services.document_deletion_service import DocumentDeletionError, delete_owned_document
from app.services.supabase_storage_service import SupabaseStorageError
from app.services.text_extraction_service import ExtractionResult
from app.services.knowledge_retrieval_service import search_owned_chunks
from app.services.sandbox_workflow_service import cancel_pending_workflow, create_email_workflow, create_lead_update_workflow, create_support_workflow, create_workflow, owned_workflow, resume_workflow
from app.graph.sandbox_checkpoints import checkpoint_saver
from app.graph.sandbox_sales import build_graph
from app.services.sandbox_job_service import claim_job, run_one
from types import SimpleNamespace


@unittest.skipUnless(os.environ.get("AGENTX_ISOLATED_POSTGRES_TESTS") == "1", "Requires explicitly enabled isolated PostgreSQL")
class IsolatedPostgresTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("APP_ENV") != "test":
            raise RuntimeError("Refusing PostgreSQL tests outside test environment")
        cls.engine = get_engine()
        url = cls.engine.url
        if (url.host, url.port, url.database, url.username) != ("127.0.0.1", 5433, "agentx_test", "agentx_test"):
            raise RuntimeError("Refusing unexpected PostgreSQL target")
        with cls.engine.connect() as connection:
            identity = connection.execute(text("select current_database(), current_user")).one()
            if tuple(identity) != ("agentx_test", "agentx_test"):
                raise RuntimeError("Refusing unexpected connected database identity")
            revision = connection.execute(text("select version_num from alembic_version")).scalar_one()
            if revision != "20261204_02":
                raise RuntimeError("Unexpected test schema revision")
        cls.factory = sessionmaker(cls.engine, expire_on_commit=False)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()
        get_engine.cache_clear()

    def race(self, callback_a, callback_b):
        barrier = threading.Barrier(2, timeout=10)
        def run(callback):
            with self.factory() as db:
                barrier.wait()
                try:
                    return callback(db)
                except HTTPException as exc:
                    return exc.status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run, callback_a), pool.submit(run, callback_b)]
            return [future.result(timeout=20) for future in futures]

    def test_planned_chat_delegates_with_owner_scoped_history_and_task_evidence(self):
        from app.api.routes.agent import chat
        from app.schemas import ChatRequest
        from app.services.conversation_service import generation_history, message
        from app.models import Agent
        objective = "Review this lead and classify its support complaint"
        steps = [
            {"step_id":"lead", "agent":"sales", "tool":"search_leads", "description":"Review lead"},
            {"step_id":"ticket", "agent":"support", "tool":"classify_support_ticket",
             "description":"Classify complaint", "depends_on":["lead"]},
        ]
        with self.factory() as db:
            owner = User(name="Planning", email=f"{uuid.uuid4()}@example.test")
            db.add(owner)
            db.commit()
            with patch("app.agents.planning.generate_response", return_value=("fixture",json.dumps({"objective":objective,"steps":steps}))), patch("app.api.routes.agent.generate_response", return_value=("fixture","Synthetic summary")):
                app.dependency_overrides[get_authenticated_identity]=lambda: SimpleNamespace(id=owner.id)
                app.dependency_overrides[get_current_user]=lambda: owner
                app.dependency_overrides[get_db_session]=lambda: db
                try:
                    with TestClient(app) as client:
                        response=client.post('/api/v1/agent/chat',json={'message':objective,'plan_with_gemini':True})
                        self.assertEqual(response.status_code,200)
                        result=SimpleNamespace(**response.json())
                        result.task_id=uuid.UUID(result.task_id)
                        result.conversation_id=uuid.UUID(result.conversation_id)
                        self.assertEqual([row['status'] for row in result.steps],['completed','skipped'])
                        activities=client.get('/api/v1/activity')
                        self.assertEqual(activities.status_code,200)
                        self.assertEqual(len([row for row in activities.json() if row['task_id']==str(result.task_id)]),1)
                finally:
                    app.dependency_overrides.pop(get_authenticated_identity,None)
                    app.dependency_overrides.pop(get_current_user,None)
                    app.dependency_overrides.pop(get_db_session,None)
            self.assertEqual(result.status,"completed")
            task = db.get(Task,result.task_id)
            self.assertEqual([row["step_id"] for row in task.result["tools"]], ["lead","ticket"])
            executions = db.query(ToolExecution).filter_by(task_id=task.id).all()
            self.assertEqual({db.get(Agent,row.agent_id).agent_type for row in executions},{"sales"})
            self.assertEqual(task.result['tools'][1]['status'],'skipped')
            self.assertEqual(task.result['tools'][1]['skip_reason'],'required_record_source_missing')
            message(db,result.conversation_id,"assistant","Private document quotation",{"ordinary_chat":False})
            history = generation_history(db,result.conversation_id,owner.id)
            self.assertEqual([row["text"] for row in history],[objective,"Synthetic summary"])
            self.assertEqual(generation_history(db,result.conversation_id,uuid.uuid4()),[])

    def test_idempotency_key_serializes_sandbox_submissions_and_rejects_mismatch(self):
        from app.api.routes.sandbox_workflows import create, draft_email, CreateRequest, EmailDraftRequest
        from app.api.routes.sandbox_leads import propose_update, LeadUpdateProposal
        with self.factory() as db:
            owner=User(name='Idempotency test',email=f'{uuid.uuid4()}@example.test')
            db.add(owner); db.commit(); owner_id=owner.id
        identity=SimpleNamespace(id=owner_id)
        key=uuid.uuid4()
        request=CreateRequest(objective='Synthetic idempotency',company=f'Company {uuid.uuid4()}')
        def create_request(db):
            return create(request,db,identity,key)['id']
        results=self.race(create_request,create_request)
        self.assertEqual(results[0],results[1])
        workflow_id=results[0]
        with self.factory() as db:
            self.assertEqual(db.query(SandboxWorkflow).filter_by(user_id=owner_id,idempotency_key=key).count(),1)
            with self.assertRaises(HTTPException) as raised:
                create(CreateRequest(objective='Different',company='Different'),db,identity,key)
            self.assertEqual(raised.exception.status_code,409)
            db.rollback()
            workflow=db.get(SandboxWorkflow,workflow_id)
            decide(db,workflow.approval_id,True,owner_id)
        with self.factory() as db:
            another=User(name='Second owner',email=f'{uuid.uuid4()}@example.test')
            db.add(another); db.commit()
            second=create(CreateRequest(objective='Separate owner',company=f'Separate {uuid.uuid4()}'),db,SimpleNamespace(id=another.id),key)
            self.assertNotEqual(second['id'],workflow_id)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            lead=db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner_id).one()
            lead_id=lead.id
        email_key=uuid.uuid4()
        def email_request(db):
            return draft_email(workflow_id,EmailDraftRequest(recipient='demo@example.test'),db,identity,email_key)['id']
        email_results=self.race(email_request,email_request)
        self.assertEqual(email_results[0],email_results[1])
        with self.factory() as db:
            with self.assertRaises(HTTPException) as raised:
                draft_email(workflow_id,EmailDraftRequest(recipient='other@example.test'),db,identity,email_key)
            self.assertEqual(raised.exception.status_code,409)
            db.rollback()
            repeated=draft_email(workflow_id,EmailDraftRequest(recipient='demo@example.test'),db,identity,uuid.uuid4())
            self.assertNotEqual(repeated['id'],email_results[0])
        update_key=uuid.uuid4()
        def update_request(db):
            return propose_update(lead_id,LeadUpdateProposal(notes='Updated synthetic notes'),db,identity,update_key)['id']
        update_results=self.race(update_request,update_request)
        self.assertEqual(update_results[0],update_results[1])
        with self.factory() as db:
            with self.assertRaises(HTTPException) as raised:
                propose_update(lead_id,LeadUpdateProposal(notes='Changed'),db,identity,update_key)
            self.assertEqual(raised.exception.status_code,409)
        with self.factory() as db:
            self.assertEqual(db.query(SandboxWorkflow).filter_by(user_id=owner_id,idempotency_key=email_key).count(),1)
            self.assertEqual(db.query(SandboxWorkflow).filter_by(user_id=owner_id,idempotency_key=update_key).count(),1)

    def test_simultaneous_provisioning_same_subject_and_email_collision(self):
        subject = uuid.uuid4()
        email = f"{uuid.uuid4()}@example.test"
        def provision(db):
            return get_current_user(AuthenticatedIdentity(subject, email), db).id
        outcomes = self.race(provision, provision)
        self.assertEqual(outcomes[0], outcomes[1])
        with self.factory() as db:
            self.assertEqual(db.query(User).filter_by(supabase_subject=subject).count(), 1)
            with self.assertRaises(HTTPException) as raised:
                get_current_user(AuthenticatedIdentity(uuid.uuid4(), email), db)
            self.assertEqual(raised.exception.status_code, 409)

    def test_legacy_email_never_links_to_new_subject(self):
        email = f"{uuid.uuid4()}@example.test"
        with self.factory() as db:
            legacy = User(name="Legacy", email=email)
            db.add(legacy); db.commit()
            with self.assertRaises(HTTPException) as raised:
                get_current_user(AuthenticatedIdentity(uuid.uuid4(), email), db)
            self.assertEqual(raised.exception.status_code, 409)
            db.refresh(legacy)
            self.assertIsNone(legacy.supabase_subject)

    def test_simultaneous_distinct_subjects_with_same_email(self):
        email = f"{uuid.uuid4()}@example.test"
        first, second = uuid.uuid4(), uuid.uuid4()
        results = self.race(
            lambda db: get_current_user(AuthenticatedIdentity(first, email), db).id,
            lambda db: get_current_user(AuthenticatedIdentity(second, email), db).id,
        )
        self.assertEqual(results.count(409), 1)
        with self.factory() as db:
            self.assertEqual(db.query(User).filter_by(email=email).count(), 1)

    def make_approval(self):
        with self.factory() as db:
            user = User(name="Approval user", email=f"{uuid.uuid4()}@example.test")
            db.add(user); db.flush()
            conversation = Conversation(user_id=user.id, title="Test", status="open")
            db.add(conversation); db.flush()
            task = Task(conversation_id=conversation.id, title="Test", description="Test", status="awaiting_approval", priority="normal")
            db.add(task); db.flush()
            approval = Approval(task_id=task.id, action_type="mock", action_payload={}, status="pending")
            db.add(approval); db.commit()
            return user.id, task.id, approval.id

    def test_concurrent_decisions_are_atomic(self):
        for other_decision in (True, False):
            with self.subTest(other_decision=other_decision):
                owner, task_id, approval_id = self.make_approval()
                results = self.race(lambda db: decide(db, approval_id, True, owner).status,
                                    lambda db: decide(db, approval_id, other_decision, owner).status)
                self.assertEqual(results.count(409), 1)
                self.assertEqual(len([x for x in results if x in ("approved", "rejected")]), 1)
                with self.factory() as db:
                    approval = db.get(Approval, approval_id)
                    task = db.get(Task, task_id)
                    self.assertEqual(task.status, "awaiting_execution" if approval.status == "approved" else "rejected")
                    with self.assertRaises(HTTPException) as raised:
                        decide(db, approval_id, True, owner)
                    self.assertEqual(raised.exception.status_code, 409)
                    with self.assertRaises(HTTPException) as raised:
                        decide(db, approval_id, True, uuid.uuid4())
                    self.assertEqual(raised.exception.status_code, 404)

    def test_approval_retry_key_is_idempotent_under_concurrency(self):
        owner, task_id, approval_id = self.make_approval()
        key = uuid.uuid4()
        results = self.race(lambda db: decide(db, approval_id, True, owner, decision_key=key).status,
                            lambda db: decide(db, approval_id, True, owner, decision_key=key).status)
        self.assertEqual(results.count('approved'), 2)
        with self.factory() as db:
            self.assertEqual(db.get(Approval, approval_id).decision_key, key)
            with self.assertRaises(HTTPException) as conflict:
                decide(db, approval_id, False, owner, 'different', decision_key=key)
            self.assertEqual(conflict.exception.status_code, 409)
            with self.assertRaises(HTTPException) as outsider:
                decide(db, approval_id, True, uuid.uuid4(), decision_key=key)
            self.assertEqual(outsider.exception.status_code, 404)

    def test_approval_retry_key_over_http(self):
        owner, _, approval_id = self.make_approval()
        key = str(uuid.uuid4())
        def db_override():
            with self.factory() as db:
                yield db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=owner)
        app.dependency_overrides[get_authenticated_identity] = lambda: AuthenticatedIdentity(uuid.uuid4(), 'synthetic@example.test')
        app.dependency_overrides[get_db_session] = db_override
        try:
            with TestClient(app) as client:
                path = f'/api/v1/approvals/{approval_id}'
                headers = {'Idempotency-Key': key}
                first = client.post(path + '/approve', headers=headers, json={})
                replay = client.post(path + '/approve', headers=headers, json={})
                conflict = client.post(path + '/reject', headers=headers, json={})
                self.assertEqual((first.status_code, replay.status_code, conflict.status_code), (200, 200, 409))
                self.assertEqual(first.json()['id'], replay.json()['id'])
        finally:
            app.dependency_overrides.pop(get_current_user, None)
            app.dependency_overrides.pop(get_authenticated_identity, None)
            app.dependency_overrides.pop(get_db_session, None)

    def test_two_user_http_authorization_on_postgresql(self):
        owner, task_id, approval_id = self.make_approval()
        subject_a, subject_b = uuid.uuid4(), uuid.uuid4()
        with self.factory() as db:
            owner_user = db.get(User, owner)
            owner_user.supabase_subject = subject_b
            other = User(name="Other", email=f"{uuid.uuid4()}@example.test", supabase_subject=subject_a)
            db.add(other)
            task = db.get(Task, task_id)
            conversation_id = task.conversation_id
            document = Document(user_id=owner, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="queued", metadata_={})
            db.add(document); db.flush()
            document_id = document.id
            execution = ToolExecution(task_id=task_id, tool_name="mock", status="success", input_data={}, output_data={})
            db.add(execution); db.flush()
            execution_id = execution.id
            db.add(Message(conversation_id=conversation_id, role="user", content="test"))
            db.commit()

        def fake_identity(authorization: str = Header(default="")):
            subjects = {"Bearer local-a": subject_a, "Bearer local-b": subject_b}
            if authorization not in subjects:
                raise HTTPException(401, "Invalid authentication")
            return AuthenticatedIdentity(subjects[authorization], "test@example.test")

        def fake_db():
            with self.factory() as db:
                yield db

        app.dependency_overrides[get_authenticated_identity] = fake_identity
        app.dependency_overrides[get_db_session] = fake_db
        try:
            with TestClient(app) as client:
                a, b = {"Authorization": "Bearer local-a"}, {"Authorization": "Bearer local-b"}
                self.assertEqual(client.get("/api/v1/conversations").status_code, 401)
                self.assertEqual(client.get("/api/v1/conversations", headers={"Authorization": "Bearer invalid"}).status_code, 401)
                for path in (f"/api/v1/conversations/{conversation_id}", f"/api/v1/conversations/{conversation_id}/messages", f"/api/v1/documents/{document_id}", f"/api/v1/approvals/{approval_id}", f"/api/v1/activity/{execution_id}"):
                    self.assertEqual(client.get(path, headers=a).status_code, 404)
                    self.assertEqual(client.get(path, headers=b).status_code, 200)
                for path in ("/api/v1/conversations", "/api/v1/agent/tasks", "/api/v1/approvals", "/api/v1/activity", "/api/v1/documents"):
                    self.assertEqual(client.get(path, headers=a).json(), [])
                self.assertEqual(client.get("/api/v1/conversations?limit=1&offset=1", headers=a).json(), [])
                self.assertEqual(len(client.get("/api/v1/conversations?limit=1&offset=0", headers=b).json()), 1)
                self.assertEqual(client.post(f"/api/v1/approvals/{approval_id}/approve", headers=a, json={}).status_code, 404)
                self.assertEqual(client.post(f"/api/v1/documents/{document_id}/process", headers=a).status_code, 404)
                storage = Mock()
                with patch("app.api.routes.documents.get_settings", return_value=SimpleNamespace(document_deletion_enabled=True)), patch("app.api.routes.documents.SupabaseStorageService.from_settings", return_value=storage):
                    self.assertEqual(client.delete(f"/api/v1/documents/{document_id}", headers=a).status_code, 204)
                    storage.delete_object.assert_not_called()
                self.assertEqual(client.post("/api/v1/documents", headers=a, data={"user_id": str(owner)}, files={"file": ("test.pdf", b"%PDF-1.7", "application/pdf")}).status_code, 404)
                for path in ("/api/v1/agent/chat", "/api/v1/agent/run"):
                    self.assertEqual(client.post(path, headers=a, json={"message":"hello", "conversation_id":str(conversation_id)}).status_code, 404)
                response = client.post("/api/v1/conversations", headers=a, json={"title":"Ownership test", "user_id":str(owner)})
                self.assertEqual(response.status_code, 201)
                self.assertNotEqual(response.json()["user_id"], str(owner))
                response = client.post(f"/api/v1/approvals/{approval_id}/approve", headers=b, json={"approved_by":"spoof"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["approved_by"], str(owner))
            with self.factory() as db:
                self.assertEqual(db.get(Approval, approval_id).status, "approved")
        finally:
            app.dependency_overrides.clear()

    def test_failed_approval_commit_rolls_back_task_and_decision(self):
        owner, task_id, approval_id = self.make_approval()
        with self.factory() as db:
            def fail_commit(_session):
                raise RuntimeError("simulated commit failure")
            event.listen(db, "before_commit", fail_commit)
            with self.assertRaises(RuntimeError):
                decide(db, approval_id, True, owner)
        with self.factory() as db:
            self.assertEqual(db.get(Approval, approval_id).status, "pending")
            self.assertEqual(db.get(Task, task_id).status, "awaiting_approval")

    def test_document_claim_expiry_fences_stale_worker(self):
        settings = SimpleNamespace(document_processing_max_attempts=3, document_processing_lease_seconds=60, gemini_embedding_model="test-model", gemini_embedding_dimensions=768)
        with self.factory() as db:
            owner = User(name="Document test", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            doc = Document(user_id=owner.id, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="queued", metadata_={})
            db.add(doc); db.commit()
            owner_id, doc_id = owner.id, doc.id
        first, second = uuid.uuid4(), uuid.uuid4()
        with self.factory() as db:
            self.assertIsNone(_claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, first))
        with self.factory() as db:
            with self.assertRaises(DocumentProcessingError) as raised:
                _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, second)
            self.assertEqual(raised.exception.code, "document_processing_conflict")
        with self.engine.begin() as connection:
            connection.execute(text("update documents set processing_lease_expires_at=now()-interval '1 second' where id=:id"), {"id":doc_id})
        with self.factory() as db:
            self.assertIsNone(_claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, second))
        chunk = DocumentTextChunk(0, "test content", {"sources":[]}, 12)
        embedding = ChunkEmbedding(0, [0.1]*768, 768, "test-model")
        with self.factory() as db:
            with self.assertRaises(DocumentProcessingError) as raised:
                _persist_processed_chunks(db, db.get(Document, doc_id), [chunk], [embedding], first)
            self.assertEqual(raised.exception.code, "document_claim_lost")
            db.rollback()
            _mark_document_failed(db, db.get(Document, doc_id), "old_worker", first)
            self.assertEqual(db.get(Document, doc_id).status, "processing")
        with self.factory() as db:
            _persist_processed_chunks(db, db.get(Document, doc_id), [chunk], [embedding], second)
            self.assertEqual(db.get(Document, doc_id).status, "ready")
            self.assertEqual(db.query(DocumentChunk).filter_by(document_id=doc_id).count(), 1)

    def test_concurrent_document_claim_and_failed_chunk_replacement(self):
        settings = SimpleNamespace(document_processing_max_attempts=3, document_processing_lease_seconds=60, gemini_embedding_model="test-model", gemini_embedding_dimensions=768)
        with self.factory() as db:
            owner = User(name="Document race", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            doc = Document(user_id=owner.id, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="queued", metadata_={})
            db.add(doc); db.flush()
            db.add(DocumentChunk(document_id=doc.id, chunk_index=0, content="original", content_hash="b"*64, source_metadata={}, embedding_model="test-model", embedding_dimensions=768, embedding=[0.1]*768))
            db.commit()
            owner_id, doc_id = owner.id, doc.id
        tokens = [uuid.uuid4(), uuid.uuid4()]
        def claim(db, token):
            try:
                _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, token)
                return token
            except DocumentProcessingError as exc:
                return exc.code
        results = self.race(lambda db: claim(db, tokens[0]), lambda db: claim(db, tokens[1]))
        self.assertEqual(results.count("document_processing_conflict"), 1)
        winning_token = next(value for value in results if isinstance(value, uuid.UUID))
        chunk = DocumentTextChunk(0, "replacement", {"sources":[]}, 11)
        invalid = ChunkEmbedding(0, [0.1]*768, 512, "test-model")
        with self.factory() as db:
            with self.assertRaises(SQLAlchemyError):
                _persist_processed_chunks(db, db.get(Document, doc_id), [chunk], [invalid], winning_token)
            db.rollback()
        with self.factory() as db:
            self.assertEqual(db.query(DocumentChunk).filter_by(document_id=doc_id).one().content, "original")
            self.assertEqual(db.get(Document, doc_id).status, "processing")

    def test_legacy_stale_claim_recovers_and_retry_limit_is_enforced(self):
        settings = SimpleNamespace(document_processing_max_attempts=1, document_processing_lease_seconds=60, gemini_embedding_model="test-model", gemini_embedding_dimensions=768)
        with self.factory() as db:
            owner = User(name="Legacy processing", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            doc = Document(user_id=owner.id, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="processing", metadata_={})
            db.add(doc); db.commit()
            owner_id, doc_id = owner.id, doc.id
        token = uuid.uuid4()
        with self.factory() as db:
            self.assertIsNone(_claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, token))
            _mark_document_failed(db, db.get(Document, doc_id), "test_failure", token)
        with self.factory() as db:
            with self.assertRaises(DocumentProcessingError) as raised:
                _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, uuid.uuid4())
            self.assertEqual(raised.exception.code, "document_retry_limit")

    def test_full_document_processing_persists_under_valid_lease(self):
        settings = SimpleNamespace(document_processing_max_attempts=3, document_processing_lease_seconds=60, gemini_embedding_model="test-model", gemini_embedding_dimensions=768)
        with self.factory() as db:
            owner = User(name="Pipeline test", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            document_id = uuid.uuid4()
            source_bytes = Path(__file__).read_bytes()
            doc = Document(id=document_id, user_id=owner.id, storage_path=f"users/{owner.id}/documents/{document_id}/source.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=len(source_bytes), checksum_sha256=hashlib.sha256(source_bytes).hexdigest(), status="queued", metadata_={})
            db.add(doc); db.commit()
            owner_id = owner.id
        storage = SimpleNamespace(downloaded_object=lambda *_args, **_kwargs: nullcontext(Path(__file__)))
        chunk = DocumentTextChunk(0, "document content", {"sources":[{"page_number":1}]}, 16)
        with self.factory() as db:
            def extractor(*_args):
                self.assertFalse(db.in_transaction())
                return ExtractionResult("document content", {"format":"pdf"})
            def embedder(_chunks):
                self.assertFalse(db.in_transaction())
                return [ChunkEmbedding(0, [0.1]*768, 768, "test-model")]
            result = process_document(db, document_id, owner_id, storage=storage,
                extractor=extractor,
                chunker=lambda _extraction: [chunk],
                embedder=embedder, settings=settings)
            self.assertEqual(result.status, "ready")
            self.assertEqual(db.query(DocumentChunk).filter_by(document_id=document_id).one().content, "document content")
            self.assertEqual(db.get(Document, document_id).processing_attempts, 1)

    def test_retry_backoff_and_permanent_failures_are_enforced(self):
        settings = SimpleNamespace(document_processing_max_attempts=3, document_processing_lease_seconds=60, gemini_embedding_model="test-model", gemini_embedding_dimensions=768)
        with self.factory() as db:
            owner = User(name="Retry test", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            doc = Document(user_id=owner.id, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="queued", metadata_={})
            db.add(doc); db.commit()
            owner_id, doc_id = owner.id, doc.id
        token = uuid.uuid4()
        with self.factory() as db:
            _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, token)
            _mark_document_failed(db, db.get(Document, doc_id), "storage_download_failed", token, retryable=True, backoff_seconds=60)
        with self.factory() as db:
            with self.assertRaises(DocumentProcessingError) as raised:
                _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, uuid.uuid4())
            self.assertEqual(raised.exception.code, "document_retry_wait")
        with self.engine.begin() as connection:
            connection.execute(text("update documents set processing_next_retry_at=now()-interval '1 second' where id=:id"), {"id":doc_id})
        second = uuid.uuid4()
        with self.factory() as db:
            _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, second)
            _mark_document_failed(db, db.get(Document, doc_id), "text_extraction_failed", second, retryable=False)
        with self.factory() as db:
            with self.assertRaises(DocumentProcessingError) as raised:
                _claim_document_for_processing(db, db.get(Document, doc_id), owner_id, settings, uuid.uuid4())
            self.assertEqual(raised.exception.code, "document_retry_permanent")

    def test_document_deletion_is_owner_scoped_and_retryable(self):
        with self.factory() as db:
            owner = User(name="Deletion test", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            document_id = uuid.uuid4()
            doc = Document(id=document_id, user_id=owner.id, storage_path=f"users/{owner.id}/documents/{document_id}/source.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="ready", metadata_={})
            db.add(doc); db.flush()
            db.add(DocumentChunk(document_id=doc.id, chunk_index=0, content="test", content_hash="b"*64, source_metadata={}, embedding_model="test-model", embedding_dimensions=768, embedding=[0.1]*768))
            db.commit()
            owner_id = owner.id
        storage = Mock()
        with self.factory() as db:
            delete_owned_document(db, document_id, uuid.uuid4(), storage)
            storage.delete_object.assert_not_called()
            self.assertIsNotNone(db.get(Document, document_id))
        storage.delete_object.side_effect = SupabaseStorageError("storage_timeout", "private details")
        with self.factory() as db:
            with self.assertRaises(DocumentDeletionError) as raised:
                delete_owned_document(db, document_id, owner_id, storage)
            self.assertEqual(raised.exception.code, "storage_cleanup_failed")
        with self.factory() as db:
            self.assertEqual(db.get(Document, document_id).status, "deleting")
            self.assertEqual(db.query(DocumentChunk).filter_by(document_id=document_id).count(), 1)
        storage.delete_object.side_effect = None
        with self.factory() as db:
            delete_owned_document(db, document_id, owner_id, storage)
        with self.factory() as db:
            self.assertIsNone(db.get(Document, document_id))
            self.assertEqual(db.query(DocumentChunk).filter_by(document_id=document_id).count(), 0)
        storage.delete_object.assert_called_with(f"users/{owner_id}/documents/{document_id}/source.pdf", missing_ok=True)

    def test_document_deletion_rejects_active_processing(self):
        with self.factory() as db:
            owner = User(name="Active document", email=f"{uuid.uuid4()}@example.test")
            db.add(owner); db.flush()
            document_id = uuid.uuid4()
            db.add(Document(id=document_id, user_id=owner.id, storage_path=f"users/{owner.id}/documents/{document_id}/source.pdf", original_filename="test.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="processing", metadata_={}))
            db.commit()
            owner_id = owner.id
        storage = Mock()
        with self.factory() as db:
            with self.assertRaises(DocumentDeletionError) as raised:
                delete_owned_document(db, document_id, owner_id, storage)
            self.assertEqual(raised.exception.code, "document_processing_conflict")
        storage.delete_object.assert_not_called()

    def test_vector_search_scopes_owner_status_and_model_before_limit(self):
        with self.factory() as db:
            first = User(name="Search A", email=f"{uuid.uuid4()}@example.test")
            second = User(name="Search B", email=f"{uuid.uuid4()}@example.test")
            db.add_all([first, second]); db.flush()
            first_id, second_id = first.id, second.id
            def add_document(owner_id, status, model, content, vector):
                doc = Document(user_id=owner_id, storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="source.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status=status, metadata_={})
                db.add(doc); db.flush()
                db.add(DocumentChunk(document_id=doc.id, chunk_index=0, content=content, content_hash="b"*64, source_metadata={"page":1}, embedding_model=model, embedding_dimensions=768, embedding=vector))
            vector_a = [1.0] + [0.0]*767
            add_document(first_id, "ready", "test-model", "owner match", vector_a)
            add_document(second_id, "ready", "test-model", "other user", vector_a)
            add_document(first_id, "failed", "test-model", "failed document", vector_a)
            add_document(first_id, "ready", "other-model", "wrong model", vector_a)
            db.commit()
        with self.factory() as db:
            results = search_owned_chunks(db, first_id, vector_a, embedding_model="test-model", top_k=1, max_distance=0.1)
            self.assertEqual([item.content for item in results], ["owner match"])
            self.assertEqual(results[0].source_metadata, {"page":1})
        with self.factory() as db:
            results = search_owned_chunks(db, second_id, vector_a, embedding_model="test-model", top_k=5, max_distance=0.1)
            self.assertEqual([item.content for item in results], ["other user"])

    def test_sandbox_approval_execution_and_concurrent_resume(self):
        with self.factory() as db:
            user = User(name="Sandbox test", email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit()
            owner=user.id
            workflow=create_workflow(db,owner,"Research a synthetic company", "Example Company")
            workflow_id,approval_id=workflow.id,workflow.approval_id
            self.assertEqual(workflow.status,"awaiting_approval")
            with checkpoint_saver() as saver:
                snapshot=build_graph(saver).get_state({"configurable":{"thread_id":str(workflow_id)}})
                self.assertEqual(snapshot.next,("approval",))
            with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id)
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
            decide(db,approval_id,True,owner)
        outcomes=self.race(lambda db: resume_workflow(db,owner,workflow_id).status,lambda db: resume_workflow(db,owner,workflow_id).status)
        self.assertGreaterEqual(outcomes.count('completed'),1)
        self.assertTrue(set(outcomes).issubset({'completed',409}))
        with self.factory() as db:
            lead=db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).one()
            self.assertEqual(lead.company,"Example Company")
            self.assertEqual(db.query(ToolExecution).filter_by(task_id=db.get(SandboxWorkflow,workflow_id).task_id,tool_name="sandbox_create_crm_lead").count(),1)
            with self.assertRaises(HTTPException): owned_workflow(db,uuid.uuid4(),workflow_id)
        with checkpoint_saver() as saver:
            snapshot=build_graph(saver).get_state({"configurable":{"thread_id":str(workflow_id)}})
            self.assertTrue(snapshot.values["approval_resumed"])
            self.assertEqual(snapshot.next,())

    def test_sandbox_rejection_and_approval_payload_tampering_fail_closed(self):
        with self.factory() as db:
            user=User(name="Sandbox rejection",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            rejected=create_workflow(db,owner,"A synthetic objective","First Co")
            rejected_id,approval_id=rejected.id,rejected.approval_id
            decide(db,approval_id,False,owner,"No")
            with self.assertRaises(HTTPException): resume_workflow(db,owner,rejected_id)
            changed=create_workflow(db,owner,"A second objective","Second Co")
            changed_id,approval_id=changed.id,changed.approval_id
            decide(db,approval_id,True,owner)
            approval=db.get(Approval,approval_id); approval.action_payload=dict(approval.action_payload,company="Unexpected Co"); db.commit()
            with self.assertRaises(HTTPException): resume_workflow(db,owner,changed_id)
            self.assertEqual(db.query(SandboxLead).filter(SandboxLead.workflow_id.in_([rejected_id,changed_id])).count(),0)

    def test_sandbox_http_workflow_isolated_by_owner(self):
        with self.factory() as db:
            users=[User(name="Sandbox user",email=f"{uuid.uuid4()}@example.test") for _ in range(2)]
            db.add_all(users); db.commit(); owner,other=[u.id for u in users]
        def db_dependency():
            with self.factory() as db: yield db
        def user_dependency(authorization: str = Header(default="")):
            if authorization not in ("Bearer owner","Bearer other"): raise HTTPException(401)
            return SimpleNamespace(id=owner if authorization == "Bearer owner" else other)
        app.dependency_overrides[get_db_session]=db_dependency
        app.dependency_overrides[get_current_user]=user_dependency
        app.dependency_overrides[get_authenticated_identity]=lambda: SimpleNamespace(subject=uuid.uuid4())
        try:
            with patch("app.api.routes.sandbox_workflows.get_settings",return_value=SimpleNamespace(sandbox_workflows_enabled=True)):
                with TestClient(app) as client:
                    created=client.post("/api/v1/sandbox/workflows",headers={"Authorization":"Bearer owner"},json={"objective":"Research a synthetic lead","company":"Fixture Company"})
                    self.assertEqual(created.status_code,201,created.text)
                    data=created.json(); path=f"/api/v1/sandbox/workflows/{data['id']}"
                    self.assertEqual(client.get(path,headers={"Authorization":"Bearer other"}).status_code,404)
                    self.assertEqual(client.post(path+"/resume",headers={"Authorization":"Bearer other"}).status_code,404)
                    self.assertEqual(client.post(f"/api/v1/approvals/{data['approval_id']}/approve",headers={"Authorization":"Bearer other"},json={}).status_code,404)
                    self.assertEqual(client.post(f"/api/v1/approvals/{data['approval_id']}/approve",headers={"Authorization":"Bearer owner"},json={}).status_code,200)
                # New application client: database state is not process-local.
                with TestClient(app) as client:
                    done=client.post(path+"/resume",headers={"Authorization":"Bearer owner"})
                    self.assertEqual(done.status_code,200,done.text)
                    self.assertEqual(done.json()["lead"]["company"],"Fixture Company")
                    self.assertEqual(done.json()["status"],"completed")
                    owner_queue=client.get("/api/v1/sandbox/queue",headers={"Authorization":"Bearer owner"})
                    other_queue=client.get("/api/v1/sandbox/queue",headers={"Authorization":"Bearer other"})
                    self.assertEqual(owner_queue.status_code,200)
                    self.assertEqual(owner_queue.json()["completed"],1)
                    self.assertEqual(owner_queue.json()["worker_status"],"not_observed")
                    self.assertEqual(other_queue.json()["completed"],0)
                    lead_id=done.json()["lead"]["id"]
                    self.assertEqual(client.get(f"/api/v1/sandbox/leads/{lead_id}",headers={"Authorization":"Bearer owner"}).status_code,200)
                    self.assertEqual(client.get(f"/api/v1/sandbox/leads/{lead_id}",headers={"Authorization":"Bearer other"}).status_code,404)
                    self.assertEqual(len(client.get("/api/v1/sandbox/leads?search=Fixture",headers={"Authorization":"Bearer owner"}).json()),1)
                    self.assertEqual(client.get("/api/v1/sandbox/leads",headers={"Authorization":"Bearer other"}).json(),[])
                    update_path=f"/api/v1/sandbox/leads/{lead_id}/update-proposal"
                    self.assertEqual(client.post(update_path,headers={"Authorization":"Bearer other"},json={"notes":"Unauthorized"}).status_code,404)
                    update=client.post(update_path,headers={"Authorization":"Bearer owner"},json={"notes":"Synthetic verified note"})
                    self.assertEqual(update.status_code,201,update.text)
                    proposal=update.json()
                    self.assertNotEqual(client.get(f"/api/v1/sandbox/leads/{lead_id}",headers={"Authorization":"Bearer owner"}).json()["notes"],"Synthetic verified note")
                    self.assertEqual(client.post(f"/api/v1/approvals/{proposal['approval_id']}/approve",headers={"Authorization":"Bearer owner"},json={}).status_code,200)
                    self.assertTrue(run_one(self.factory,workflow_id=uuid.UUID(proposal["id"])))
                    self.assertEqual(client.get(f"/api/v1/sandbox/leads/{lead_id}",headers={"Authorization":"Bearer owner"}).json()["notes"],"Synthetic verified note")
                    self.assertEqual(client.post(path+"/email-draft",headers={"Authorization":"Bearer other"},json={"recipient":"recipient@example.test"}).status_code,404)
                    self.assertEqual(client.post(path+"/email-draft",headers={"Authorization":"Bearer owner"},json={"recipient":"bad-address"}).status_code,422)
                    draft_response=client.post(path+"/email-draft",headers={"Authorization":"Bearer owner"},json={"recipient":"recipient@example.test"})
                    self.assertEqual(draft_response.status_code,201,draft_response.text)
                    email=draft_response.json(); email_path=f"/api/v1/sandbox/workflows/{email['id']}"
                    self.assertEqual(email["draft"]["recipient"],"recipient@example.test")
                    self.assertIsNone(email["outbox"])
                    self.assertEqual(client.get(email_path,headers={"Authorization":"Bearer other"}).status_code,404)
                    self.assertEqual(client.post(f"/api/v1/approvals/{email['approval_id']}/approve",headers={"Authorization":"Bearer owner"},json={}).status_code,200)
                    self.assertTrue(run_one(self.factory,workflow_id=uuid.UUID(email["id"])))
                    complete=client.get(email_path,headers={"Authorization":"Bearer owner"}).json()
                    self.assertEqual(complete["outbox"]["recipient"],"recipient@example.test")
                    self.assertEqual(complete["status"],"completed")
                    self.assertEqual(client.get("/api/v1/sandbox/workflows",headers={"Authorization":"Bearer other"}).json(),[])
        finally:
            app.dependency_overrides.clear()

    def test_sandbox_execution_failure_rolls_back_and_can_retry(self):
        with self.factory() as db:
            user=User(name="Sandbox failure",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Test rollback","Rollback Co")
            workflow_id,approval_id=workflow.id,workflow.approval_id
            decide(db,approval_id,True,owner)
        def fail_insert(mapper, connection, target):
            raise RuntimeError("controlled failure")
        event.listen(SandboxLead,"before_insert",fail_insert)
        try:
            with self.factory() as db:
                with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id)
        finally:
            event.remove(SandboxLead,"before_insert",fail_insert)
        with self.factory() as db:
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
            self.assertNotEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            with self.assertRaises(HTTPException) as waiting:resume_workflow(db,owner,workflow_id)
            self.assertEqual(waiting.exception.status_code,409)
            db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).update({'next_attempt_at':func.now()-text("interval '1 second'")})
            db.commit()
            self.assertEqual(resume_workflow(db,owner,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),1)

    def test_committed_execution_survives_reporting_failure_and_retry(self):
        with self.factory() as db:
            user=User(name="Report recovery",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic report failure","Report Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        with self.factory() as db:
            with patch.object(db,"refresh",side_effect=RuntimeError("controlled reporting failure")):
                with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id)
        with self.factory() as db:
            self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).count(),1)
            self.assertEqual(resume_workflow(db,owner,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).count(),1)

    def test_completed_workflow_rejects_inconsistent_execution_evidence(self):
        from app.api.routes.sandbox_workflows import describe
        with self.factory() as db:
            user=User(name="Evidence integrity",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic evidence test","Evidence Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            workflow=db.get(SandboxWorkflow,workflow_id)
            self.assertEqual(describe(db,workflow)["status"],"completed")
            execution=db.query(ToolExecution).filter_by(task_id=workflow.task_id,status="success").one()
            execution.output_data=dict(execution.output_data,verified=False); db.commit()
        with self.factory() as db:
            workflow=db.get(SandboxWorkflow,workflow_id)
            self.assertEqual(describe(db,workflow)["status"],"outcome_unverified")
            with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id)

    def test_approval_schedules_job_and_worker_executes_without_manual_resume(self):
        with self.factory() as db:
            user=User(name="Job owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic job","Job Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
            job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one()
            self.assertEqual(job.status,"pending")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).one().company,"Job Co")
        self.assertFalse(run_one(self.factory,workflow_id=workflow_id))

    def test_failed_approval_commit_never_leaves_a_job(self):
        with self.factory() as db:
            user=User(name="Approval rollback",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Rollback a synthetic approval","Rollback Co"); workflow_id,approval_id=workflow.id,workflow.approval_id
        with self.factory() as db:
            def fail_commit(_session): raise RuntimeError("controlled commit failure")
            event.listen(db,"before_commit",fail_commit)
            try:
                with self.assertRaises(RuntimeError): decide(db,approval_id,True,owner)
            finally: event.remove(db,"before_commit",fail_commit)
        with self.factory() as db:
            self.assertEqual(db.get(Approval,approval_id).status,"pending")
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).count(),0)

    def test_expired_job_is_reclaimed_and_stale_token_is_fenced(self):
        with self.factory() as db:
            user=User(name="Lease owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic lease","Lease Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        with self.factory() as db: old=claim_job(db,workflow_id=workflow_id)
        with self.engine.begin() as connection:
            connection.execute(text("update sandbox_execution_jobs set lease_expires_at=clock_timestamp()-interval '1 second' where id=:id"),{"id":old[0]})
        with self.factory() as db: new=claim_job(db,workflow_id=workflow_id)
        self.assertNotEqual(old[3],new[3])
        with self.factory() as db:
            with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id,claim=(old[0],old[3]))
        with self.factory() as db:
            self.assertEqual(resume_workflow(db,owner,workflow_id,claim=(new[0],new[3])).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),1)

    def test_worker_process_recovers_an_abandoned_claim(self):
        with self.factory() as db:
            user=User(name="Worker restart",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic worker restart","Recovery Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        claim_script='from app.core.database import get_session_factory; from app.services.sandbox_job_service import claim_job; from uuid import UUID; import sys; db=get_session_factory()(); claim_job(db,workflow_id=UUID(sys.argv[1])); db.close()'
        first=subprocess.run([sys.executable,"-B","-c",claim_script,str(workflow_id)],capture_output=True,text=True,timeout=40)
        self.assertEqual(first.returncode,0,"First worker process failed")
        with self.engine.begin() as connection:
            connection.execute(text("update sandbox_execution_jobs set lease_expires_at=clock_timestamp()-interval '1 second' where workflow_id=:id"),{"id":workflow_id})
        env=os.environ.copy(); env["SANDBOX_WORKFLOWS_ENABLED"]="true"
        second=subprocess.run([sys.executable,"-B","-m","scripts.sandbox_worker","--once","--workflow-id",str(workflow_id)],env=env,capture_output=True,text=True,timeout=40)
        self.assertEqual(second.returncode,0,"Recovery worker process failed")
        with self.factory() as db:
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).count(),1)

    def test_cancel_competes_atomically_with_approval(self):
        with self.factory() as db:
            user=User(name="Cancellation race",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic cancellation","Cancel Co"); workflow_id,approval_id=workflow.id,workflow.approval_id
        outcomes=self.race(lambda db: decide(db,approval_id,True,owner).status,lambda db: cancel_pending_workflow(db,owner,workflow_id).status)
        with self.factory() as db:
            approval=db.get(Approval,approval_id)
            job=db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one_or_none()
            if approval.status == "cancelled":
                self.assertIsNone(job)
                self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"cancelled")
                with self.assertRaises(HTTPException): resume_workflow(db,owner,workflow_id)
            else:
                self.assertEqual(approval.status,"approved")
                self.assertIsNotNone(job)
                self.assertIn(job.status,{"pending","cancelled"})
                if job.status=="cancelled": self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"cancelled")

    def test_expired_approval_cannot_be_decided_or_executed(self):
        with self.factory() as db:
            user=User(name="Expiry test",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            first=create_workflow(db,owner,"Expired proposal","Expired Co"); first_id,first_approval=first.id,first.approval_id
            second=create_workflow(db,owner,"Expires after approval","Expired Later Co"); second_id,second_approval=second.id,second.approval_id
            decide(db,second_approval,True,owner)
        with self.engine.begin() as connection:
            connection.execute(text("update sandbox_workflows set approval_expires_at=clock_timestamp()-interval '1 second' where id in (:first,:second)"),{"first":first_id,"second":second_id})
        with self.factory() as db:
            with self.assertRaises(HTTPException): decide(db,first_approval,True,owner)
            self.assertEqual(db.get(Approval,first_approval).status,"expired")
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=first_id).count(),0)
        self.assertTrue(run_one(self.factory,workflow_id=second_id))
        with self.factory() as db:
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=second_id).one().status,"failed")
            self.assertEqual(db.query(SandboxLead).filter(SandboxLead.workflow_id.in_([first_id,second_id])).count(),0)

    def test_cancel_queued_and_claimed_jobs_before_execution(self):
        with self.factory() as db:
            user=User(name="Cancel queued",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            queued=create_workflow(db,owner,"Cancel queued","Queue Co"); queued_id=queued.id
            decide(db,queued.approval_id,True,owner)
            claimed=create_workflow(db,owner,"Cancel claimed","Claim Co"); claimed_id=claimed.id
            decide(db,claimed.approval_id,True,owner)
        with self.factory() as db: claim=claim_job(db,workflow_id=claimed_id)
        for workflow_id in (queued_id,claimed_id):
            with self.factory() as db:
                self.assertEqual(cancel_pending_workflow(db,owner,workflow_id).status,"cancelled")
                self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"cancelled")
                self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
            self.assertFalse(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            with self.assertRaises(HTTPException): resume_workflow(db,owner,claimed_id,claim=(claim[0],claim[3]))

    def test_cancel_after_committed_action_does_not_hide_result(self):
        with self.factory() as db:
            user=User(name="Cancel completed",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Completed action","Complete Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            with self.assertRaises(HTTPException): cancel_pending_workflow(db,owner,workflow_id)
            self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),1)

    def test_worker_reconciles_lagging_job_without_reexecuting_tool(self):
        with self.factory() as db:
            owner = User(name="Queue reconciliation", email=f"{uuid.uuid4()}@example.test")
            db.add(owner)
            db.commit()
            workflow = create_workflow(db, owner.id, "Prepare a lead", "Recovery fixture")
            workflow_id = workflow.id
            decide(db, workflow.approval_id, True, owner.id)
        self.assertTrue(run_one(self.factory, workflow_id=workflow_id))
        with self.factory() as db:
            job = db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one()
            job.status = "pending"
            db.commit()
        with patch("app.services.sandbox_workflow_service.execute_tool") as execute:
            self.assertTrue(run_one(self.factory, workflow_id=workflow_id))
            execute.assert_not_called()
        with self.factory() as db:
            job = db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one()
            self.assertEqual(job.status, "completed")
            self.assertIsNone(job.lease_token)
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(), 1)

    def test_cancel_waits_for_running_business_transaction_and_reports_completion(self):
        from app.tools import sandbox_registry
        with self.factory() as db:
            user=User(name="Running cancellation",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Synthetic running action","Locked Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        entered,release=threading.Event(),threading.Event()
        original=sandbox_registry.execute_create_lead
        def held(*args,**kwargs):
            entered.set()
            if not release.wait(timeout=15): raise RuntimeError("test synchronization timed out")
            return original(*args,**kwargs)
        def cancel():
            with self.factory() as db:
                try: return cancel_pending_workflow(db,owner,workflow_id).status
                except HTTPException as exc: return exc.status_code
        with patch.object(sandbox_registry,"execute_create_lead",side_effect=held), ThreadPoolExecutor(max_workers=2) as pool:
            worker=pool.submit(run_one,self.factory,workflow_id=workflow_id)
            self.assertTrue(entered.wait(timeout=15))
            cancellation=pool.submit(cancel)
            release.set()
            self.assertTrue(worker.result(timeout=20))
            self.assertEqual(cancellation.result(timeout=20),409)
        with self.factory() as db:
            self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),1)

    def test_sandbox_email_requires_approval_and_persists_exact_outbox(self):
        with self.factory() as db:
            user=User(name="Email owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            lead_workflow=create_workflow(db,owner,"Synthetic outreach","Example Company"); lead_id=lead_workflow.id
            decide(db,lead_workflow.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=lead_id))
        with self.factory() as db:
            email=create_email_workflow(db,owner,lead_id,"recipient@example.test"); email_id,approval_id=email.id,email.approval_id
            draft=db.query(SandboxEmailDraft).filter_by(workflow_id=email_id,user_id=owner).one()
            expected=(draft.recipient,draft.subject,draft.body)
            with self.assertRaises(HTTPException): resume_workflow(db,owner,email_id)
            self.assertEqual(db.query(SandboxOutbox).filter_by(workflow_id=email_id).count(),0)
            decide(db,approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=email_id))
        with self.factory() as db:
            entry=db.query(SandboxOutbox).filter_by(workflow_id=email_id,user_id=owner).one()
            self.assertEqual((entry.recipient,entry.subject,entry.body),expected)
            self.assertEqual(db.get(SandboxWorkflow,email_id).status,"completed")
        self.assertFalse(run_one(self.factory,workflow_id=email_id))
        with self.factory() as db:
            self.assertEqual(db.query(SandboxOutbox).filter_by(workflow_id=email_id).count(),1)
            with self.assertRaises(HTTPException): owned_workflow(db,uuid.uuid4(),email_id)

    def test_changed_sandbox_email_draft_does_not_execute(self):
        with self.factory() as db:
            user=User(name="Email tamper",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            lead=create_workflow(db,owner,"Synthetic outreach","Tamper Company"); lead_id=lead.id
            decide(db,lead.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=lead_id))
        with self.factory() as db:
            email=create_email_workflow(db,owner,lead_id,"recipient@example.test"); email_id=email.id
            decide(db,email.approval_id,True,owner)
            draft=db.query(SandboxEmailDraft).filter_by(workflow_id=email_id).one(); draft.body="changed after approval"; db.commit()
        self.assertTrue(run_one(self.factory,workflow_id=email_id))
        with self.factory() as db:
            self.assertEqual(db.query(SandboxOutbox).filter_by(workflow_id=email_id).count(),0)
            self.assertNotEqual(db.get(SandboxWorkflow,email_id).status,"completed")

    def test_sandbox_support_http_escalation_is_owned_and_approved(self):
        with self.factory() as db:
            users=[User(name="Support user",email=f"{uuid.uuid4()}@example.test") for _ in range(2)]
            db.add_all(users); db.commit(); owner,other=[u.id for u in users]
        def db_dependency():
            with self.factory() as db: yield db
        def user_dependency(authorization: str = Header(default="")):
            if authorization not in ("Bearer owner","Bearer other"): raise HTTPException(401)
            return SimpleNamespace(id=owner if authorization == "Bearer owner" else other)
        app.dependency_overrides[get_db_session]=db_dependency
        app.dependency_overrides[get_current_user]=user_dependency
        app.dependency_overrides[get_authenticated_identity]=lambda: SimpleNamespace(subject=uuid.uuid4())
        try:
            with patch("app.api.routes.sandbox_workflows.get_settings",return_value=SimpleNamespace(sandbox_workflows_enabled=True)):
                with TestClient(app) as client:
                    own={"Authorization":"Bearer owner"}; foreign={"Authorization":"Bearer other"}
                    created=client.post("/api/v1/sandbox/tickets",headers=own,json={"title":"Synthetic outage","description":"The service has an outage"})
                    self.assertEqual(created.status_code,201,created.text)
                    ticket=created.json(); ticket_path=f"/api/v1/sandbox/tickets/{ticket['id']}"
                    self.assertEqual(ticket["status"],"open")
                    self.assertEqual(client.get(ticket_path,headers=foreign).status_code,404)
                    self.assertEqual(client.post(ticket_path+"/escalation",headers=foreign).status_code,404)
                    proposed=client.post(ticket_path+"/escalation",headers=own)
                    self.assertEqual(proposed.status_code,201,proposed.text)
                    workflow=proposed.json()
                    self.assertEqual(client.get(ticket_path,headers=own).json()["status"],"open")
                    self.assertEqual(client.post(f"/api/v1/approvals/{workflow['approval_id']}/approve",headers=foreign,json={}).status_code,404)
                    self.assertEqual(client.post(f"/api/v1/approvals/{workflow['approval_id']}/approve",headers=own,json={}).status_code,200)
                    self.assertTrue(run_one(self.factory,workflow_id=uuid.UUID(workflow["id"])))
                    result=client.get(ticket_path,headers=own).json()
                    self.assertEqual(result["status"],"escalated")
                    self.assertIn("review",result["response"])
                    self.assertEqual(client.get("/api/v1/sandbox/tickets",headers=foreign).json(),[])
                    self.assertEqual(client.post(ticket_path+"/resolution",headers=foreign,json={"response":"Unauthorized response"}).status_code,404)
                    resolution=client.post(ticket_path+"/resolution",headers=own,json={"response":"A human-reviewed synthetic resolution."})
                    self.assertEqual(resolution.status_code,201,resolution.text)
                    proposed_resolution=resolution.json()
                    self.assertEqual(client.get(ticket_path,headers=own).json()["status"],"escalated")
                    self.assertEqual(client.post(f"/api/v1/approvals/{proposed_resolution['approval_id']}/approve",headers=own,json={}).status_code,200)
                    self.assertTrue(run_one(self.factory,workflow_id=uuid.UUID(proposed_resolution["id"])))
                    resolved=client.get(ticket_path,headers=own).json()
                    self.assertEqual(resolved["status"],"resolved")
                    self.assertEqual(resolved["response"],"A human-reviewed synthetic resolution.")
        finally:
            app.dependency_overrides.clear()

    def test_stale_support_action_does_not_modify_ticket(self):
        with self.factory() as db:
            user=User(name="Ticket owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.flush()
            ticket=SandboxTicket(user_id=user.id,title="Synthetic issue",description="An issue",category="general",priority="normal",status="open")
            db.add(ticket); db.commit(); owner,ticket_id=user.id,ticket.id
            workflow=create_support_workflow(db,owner,ticket_id); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
            ticket=db.get(SandboxTicket,ticket_id); ticket.description="Changed after proposal"; db.commit()
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            ticket=db.get(SandboxTicket,ticket_id)
            self.assertEqual(ticket.status,"open")
            self.assertIsNone(ticket.response)
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=workflow_id).one().status,"failed")

    def test_stale_crm_update_does_not_overwrite_newer_data(self):
        with self.factory() as db:
            user=User(name="CRM update owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            workflow=create_workflow(db,owner,"Create synthetic lead","Version Co"); workflow_id=workflow.id
            decide(db,workflow.approval_id,True,owner)
        self.assertTrue(run_one(self.factory,workflow_id=workflow_id))
        with self.factory() as db:
            lead=db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).one(); lead_id=lead.id
            update=create_lead_update_workflow(db,owner,lead_id,"Approved old notes"); update_id=update.id
            decide(db,update.approval_id,True,owner)
            lead=db.get(SandboxLead,lead_id); lead.notes="Newer notes"; db.commit()
        self.assertTrue(run_one(self.factory,workflow_id=update_id))
        with self.factory() as db:
            self.assertEqual(db.get(SandboxLead,lead_id).notes,"Newer notes")
            self.assertEqual(db.query(SandboxExecutionJob).filter_by(workflow_id=update_id).one().status,"failed")

    def test_concurrent_duplicate_leads_for_same_owner_fail_closed(self):
        with self.factory() as db:
            user=User(name="Duplicate owner",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            first=create_workflow(db,owner,"First synthetic lead","  Duplicate Co  ")
            second=create_workflow(db,owner,"Second synthetic lead","duplicate co")
            first_id,second_id=first.id,second.id
            decide(db,first.approval_id,True,owner); decide(db,second.approval_id,True,owner)
        barrier=threading.Barrier(2,timeout=10)
        def run(workflow_id):
            barrier.wait(); return run_one(self.factory,workflow_id=workflow_id)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[pool.submit(run,item) for item in (first_id,second_id)]
            self.assertEqual([f.result(timeout=30) for f in results],[True,True])
        with self.factory() as db:
            self.assertEqual(db.query(SandboxLead).filter_by(user_id=owner).count(),1)
            jobs=db.query(SandboxExecutionJob).filter(SandboxExecutionJob.workflow_id.in_([first_id,second_id])).all()
            self.assertEqual(sorted(job.status for job in jobs),["completed","failed"])

    def test_database_enforces_normalized_lead_uniqueness_without_cross_user_collision(self):
        with self.factory() as db:
            users=[User(name="Unique owner",email=f"{uuid.uuid4()}@example.test") for _ in range(2)]
            db.add_all(users); db.commit(); a,b=[u.id for u in users]
            first=create_workflow(db,a,"Synthetic lead A","Unique Co"); first_id=first.id
            decide(db,first.approval_id,True,a)
            second=create_workflow(db,a,"Synthetic duplicate","duplicate candidate"); second_id=second.id
            other=create_workflow(db,b,"Synthetic lead B"," unique co "); other_id=other.id
            decide(db,other.approval_id,True,b)
        self.assertTrue(run_one(self.factory,workflow_id=first_id))
        self.assertTrue(run_one(self.factory,workflow_id=other_id))
        with self.factory() as db:
            db.add(SandboxLead(user_id=a,workflow_id=second_id,company=" UNIQUE CO ",notes="synthetic"))
            with self.assertRaises(IntegrityError): db.commit()
            db.rollback()
            self.assertEqual(db.query(SandboxLead).filter_by(user_id=a).count(),1)
            self.assertEqual(db.query(SandboxLead).filter_by(user_id=b).count(),1)

    def test_sandbox_resume_in_fresh_application_process(self):
        first = '''
import json, uuid
from app.core.database import get_session_factory
from app.models import User
from app.services.sandbox_workflow_service import create_workflow
with get_session_factory()() as db:
    u=User(name="Process test",email=str(uuid.uuid4())+"@example.test"); db.add(u); db.commit()
    w=create_workflow(db,u.id,"A synthetic restart test","Restart Co")
    print(json.dumps({"owner":str(u.id),"workflow":str(w.id),"approval":str(w.approval_id)}))
'''
        second = '''
import json, sys, uuid
from app.core.database import get_session_factory
from app.services.sandbox_workflow_service import resume_workflow
from app.services.approval_service import decide
with get_session_factory()() as db:
    decide(db,uuid.UUID(sys.argv[3]),True,uuid.UUID(sys.argv[1]))
    w=resume_workflow(db,uuid.UUID(sys.argv[1]),uuid.UUID(sys.argv[2]))
    print(json.dumps({"status":w.status}))
'''
        created=subprocess.run([sys.executable,"-B","-c",first],capture_output=True,text=True,check=True,timeout=30)
        ids=json.loads(created.stdout)
        resumed=subprocess.run([sys.executable,"-B","-c",second,ids["owner"],ids["workflow"],ids["approval"]],capture_output=True,text=True,check=True,timeout=30)
        self.assertEqual(json.loads(resumed.stdout)["status"],"completed")
        with self.factory() as db:
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=uuid.UUID(ids["workflow"]),user_id=uuid.UUID(ids["owner"])).count(),1)

    def test_sandbox_http_server_restart_before_approval(self):
        with self.factory() as db:
            users=[User(name="HTTP restart",email=f"{uuid.uuid4()}@example.test") for _ in range(2)]
            db.add_all(users); db.commit(); owner, other = [str(u.id) for u in users]
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0)); port=sock.getsockname()[1]
        token=secrets.token_hex(32)
        env=os.environ.copy(); env.update({"SANDBOX_WORKFLOWS_ENABLED":"true", "AGENTX_TEST_HTTP_TOKEN":token, "AGENTX_TEST_HTTP_PORT":str(port)})
        base=f"http://127.0.0.1:{port}"
        headers={"X-Test-User":owner,"X-Test-Token":token}
        other_headers={"X-Test-User":other,"X-Test-Token":token}
        def start():
            process=subprocess.Popen([sys.executable,"-B","-c","import runpy; runpy.run_path('tests/sandbox_http_server.py',run_name='__main__')"],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            for _ in range(100):
                if process.poll() is not None: self.fail("Isolated HTTP server failed to start")
                try:
                    if client.get(base+"/api/v1/health").status_code==200: return process
                except httpx.TransportError: pass
                time.sleep(0.1)
            process.terminate(); process.wait(timeout=10); self.fail("Isolated HTTP server did not become ready")
        def stop(process):
            process.terminate(); process.wait(timeout=10)
        with httpx.Client(trust_env=False,timeout=3) as client:
            process=start()
            try:
                created=client.post(base+"/api/v1/sandbox/workflows",headers=headers,json={"objective":"Synthetic restart objective","company":"Restart Fixture"})
                self.assertEqual(created.status_code,201)
                workflow=created.json(); self.assertEqual(workflow["approval_status"],"pending")
            finally: stop(process)
            process=start()
            try:
                path=base+"/api/v1/sandbox/workflows/"+workflow["id"]
                self.assertEqual(client.get(path,headers=other_headers).status_code,404)
                self.assertEqual(client.get(path,headers=headers).json()["approval_status"],"pending")
                approve=client.post(base+"/api/v1/approvals/"+workflow["approval_id"]+"/approve",headers=headers,json={})
                self.assertEqual(approve.status_code,200)
                self.assertEqual(client.get(path,headers=headers).json()["job"]["status"],"pending")
                worker=subprocess.run([sys.executable,"-B","-m","scripts.sandbox_worker","--once","--workflow-id",workflow["id"]],env=env,capture_output=True,text=True,timeout=40)
                self.assertEqual(worker.returncode,0,"Sandbox worker process failed")
                result=client.get(path,headers=headers)
                self.assertEqual(result.status_code,200)
                self.assertEqual(result.json()["lead"]["company"],"Restart Fixture")
            finally: stop(process)
        with self.factory() as db:
            self.assertEqual(db.query(SandboxLead).filter_by(user_id=uuid.UUID(owner),workflow_id=uuid.UUID(workflow["id"])).count(),1)

    def test_knowledge_chat_uses_real_pgvector_and_respects_owner(self):
        import json
        with self.factory() as db:
            owners = [User(name="Knowledge owner", email=f"{uuid.uuid4()}@example.test") for _ in range(2)]
            db.add_all(owners); db.flush()
            owner_ids = [owner.id for owner in owners]
            document = Document(user_id=owner_ids[0], storage_path=f"test/{uuid.uuid4()}.pdf", original_filename="synthetic.pdf", content_type="application/pdf", size_bytes=1, checksum_sha256="a"*64, status="ready", metadata_={})
            db.add(document); db.flush(); document_id = document.id
            db.add(DocumentChunk(document_id=document_id, chunk_index=0, content="Synthetic policy: returns within 30 days.", content_hash="b"*64, source_metadata={"page_number":1}, embedding_model="test-model", embedding_dimensions=768, embedding=[1.0]+[0.0]*767))
            db.commit()
        def db_dependency():
            with self.factory() as db: yield db
        def user_dependency(authorization: str = Header(default="")):
            if authorization not in ("Bearer owner", "Bearer other"): raise HTTPException(401)
            return SimpleNamespace(id=owner_ids[0 if authorization == "Bearer owner" else 1])
        app.dependency_overrides[get_db_session] = db_dependency
        app.dependency_overrides[get_current_user] = user_dependency
        app.dependency_overrides[get_authenticated_identity] = lambda: SimpleNamespace(subject=uuid.uuid4())
        provider = json.dumps({"answer":"returns within 30 days.","sources":[{"document_id":str(document_id),"chunk_index":0}]})
        try:
            with patch("app.api.routes.agent.get_settings", return_value=SimpleNamespace(knowledge_chat_enabled=True)), patch("app.services.knowledge_answer_service.get_settings", return_value=SimpleNamespace(gemini_embedding_model="test-model", gemini_embedding_dimensions=768)), patch("app.services.knowledge_answer_service.generate_query_embedding", return_value=[1.0]+[0.0]*767), patch("app.services.knowledge_answer_service.generate_response", return_value=("mock",provider)) as generate:
                with TestClient(app) as client:
                    own = client.post("/api/v1/agent/chat",headers={"Authorization":"Bearer owner"},json={"message":"What is the return policy?","use_knowledge":True})
                    self.assertEqual(own.status_code,200,own.text)
                    self.assertEqual(own.json()["sources"][0]["document_id"],str(document_id))
                    other = client.post("/api/v1/agent/chat",headers={"Authorization":"Bearer other"},json={"message":"What is the return policy?","use_knowledge":True})
                    self.assertEqual(other.status_code,200,other.text)
                    self.assertEqual(other.json()["knowledge_status"],"insufficient_evidence")
                    self.assertEqual(other.json()["sources"],[])
                    self.assertEqual(generate.call_count,1)
        finally:
            app.dependency_overrides.clear()


if __name__ == "__main__": unittest.main()
