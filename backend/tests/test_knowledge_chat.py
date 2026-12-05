"""HTTP integration of the document-question path, with mocked AI providers."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.authentication import get_current_user, get_authenticated_identity
from app.core.database import get_db_session
from app.main import app
from app.models import Agent, User, Conversation, Message, Task, Approval, ToolExecution
from app.services.knowledge_answer_service import KnowledgeAnswer


@compiles(JSONB, "sqlite")
def jsonb_sqlite(_type, _compiler, **_kwargs):
    return "JSON"


class KnowledgeChatTests(unittest.TestCase):
    @patch('app.api.routes.agent.get_settings')
    @patch('app.tools.support_tools.answer_from_owned_knowledge')
    def test_knowledge_uses_the_routed_specialist_and_preserves_citations(self,answer,settings):
        settings.return_value.knowledge_chat_enabled=True
        answer.return_value=KnowledgeAnswer(None,[],'insufficient_evidence')
        for question,agent in [('Explain company services','supervisor'),('Review sales product information','sales'),('Explain our refund policy','support'),('What does the policy mean by send emails?','supervisor')]:
            response=self.client.post('/api/v1/agent/chat',json={'message':question,'use_knowledge':True})
            self.assertEqual(response.status_code,200);self.assertEqual(response.json()['handled_by'],agent)
            self.assertEqual(response.json()['sources'],[])
            self.assertIsNone(response.json()['approval_id'])
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        for table in (User.__table__, Agent.__table__, Conversation.__table__, Message.__table__, Task.__table__, Approval.__table__, ToolExecution.__table__):
            table.create(self.engine)
        self.factory = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.user_id = uuid4()
        with self.factory() as db:
            db.add(User(id=self.user_id, name="Test", email="knowledge@example.test")); db.commit()
        def get_db():
            with self.factory() as db:
                yield db
        app.dependency_overrides[get_db_session] = get_db
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=self.user_id)
        app.dependency_overrides[get_authenticated_identity] = lambda: SimpleNamespace(subject=self.user_id)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close(); app.dependency_overrides.clear(); self.engine.dispose()

    @patch("app.api.routes.agent.get_settings")
    @patch("app.tools.support_tools.answer_from_owned_knowledge")
    def test_answer_and_citations_are_persisted_and_owned(self, answer, settings):
        settings.return_value.knowledge_chat_enabled = True
        source = {"document_id": str(uuid4()), "document_name": "policy.pdf", "chunk_index": 0, "source_metadata": {"page_number": 1}}
        answer.return_value = KnowledgeAnswer("A cited answer.", [source], "answered")
        response = self.client.post("/api/v1/agent/chat", json={"message": "What is the policy?", "use_knowledge": True, "user_id": str(uuid4())})
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["handled_by"], "supervisor")
        self.assertEqual(body["sources"], [source])
        self.assertEqual(answer.call_args.args[1], self.user_id)
        messages = self.client.get(f"/api/v1/conversations/{body['conversation_id']}/messages").json()
        self.assertEqual(messages[-1]["metadata"]["sources"], [source])
        with self.factory() as db:
            execution = db.query(ToolExecution).one()
            self.assertEqual(str(execution.task_id), body["task_id"])
            self.assertEqual(execution.status, "success")

    @patch("app.api.routes.agent.get_settings")
    def test_disabled_knowledge_chat_fails_closed(self, settings):
        settings.return_value.knowledge_chat_enabled = False
        response = self.client.post("/api/v1/agent/chat", json={"message": "Policy?", "use_knowledge": True})
        self.assertEqual(response.status_code, 503)
        with self.factory() as db:
            self.assertEqual(db.query(Task).count(), 0)

    @patch("app.api.routes.agent.get_settings")
    @patch("app.tools.support_tools.answer_from_owned_knowledge")
    def test_insufficient_evidence_is_not_fabricated(self, answer, settings):
        settings.return_value.knowledge_chat_enabled = True
        answer.return_value = KnowledgeAnswer(None, [], "insufficient_evidence")
        response = self.client.post("/api/v1/agent/chat", json={"message": "What is the policy?", "use_knowledge": True})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["knowledge_status"], "insufficient_evidence")
        self.assertEqual(response.json()["sources"], [])

    @patch("app.api.routes.agent.get_settings")
    @patch("app.tools.support_tools.answer_from_owned_knowledge")
    def test_provider_error_is_safe_and_recorded(self, answer, settings):
        settings.return_value.knowledge_chat_enabled = True
        answer.side_effect = RuntimeError("private provider details")
        response = self.client.post("/api/v1/agent/chat", json={"message": "What is the policy?", "use_knowledge": True})
        self.assertEqual(response.status_code, 502)
        self.assertNotIn("private provider details", response.text)
        with self.factory() as db:
            self.assertEqual(db.query(ToolExecution).one().status, "failed")
            self.assertEqual(db.query(Task).one().status, "failed")

    @patch("app.api.routes.agent.get_settings")
    @patch("app.tools.support_tools.answer_from_owned_knowledge")
    def test_stage_diagnostics_are_persisted_for_abstention_and_provider_failure(self,answer,settings):
        from app.services.knowledge_answer_service import KnowledgeAnswerError
        settings.return_value.knowledge_chat_enabled=True
        diagnostic={'stage':'retrieval','reason':'no_matching_ready_sources'}
        answer.return_value=KnowledgeAnswer(None,[],'insufficient_evidence',diagnostic)
        response=self.client.post('/api/v1/agent/chat',json={'message':'Policy?','use_knowledge':True})
        self.assertEqual(response.status_code,200)
        with self.factory() as db:
            self.assertEqual(db.get(Task,UUID(response.json()['task_id'])).result['knowledge_diagnostics'],diagnostic)
            self.assertEqual(db.query(ToolExecution).one().output_data['diagnostics'],diagnostic)
        answer.side_effect=KnowledgeAnswerError('Safe provider failure.','answer_generation','provider_unavailable')
        response=self.client.post('/api/v1/agent/chat',json={'message':'Policy?','use_knowledge':True})
        self.assertEqual(response.status_code,502)
        with self.factory() as db:
            failed=db.query(Task).filter_by(status='failed').one()
            self.assertEqual(failed.result['knowledge_diagnostics'],{'stage':'answer_generation','reason':'provider_unavailable'})


if __name__ == "__main__": unittest.main()
