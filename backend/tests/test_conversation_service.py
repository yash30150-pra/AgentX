import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.api.routes.conversations import create_conversation
from app.models import Agent, User
from app.schemas import ConversationCreate
from app.services.conversation_service import ConversationReferenceNotFound, create


class FakeSession:
    def __init__(self, records):
        self.records = records
        self.added = []

    def get(self, model, identity):
        return self.records.get((model, identity))

    def add(self, item):
        self.added.append(item)

    def commit(self):
        for item in self.added:
            if item.id is None:
                item.id = uuid.uuid4()

    def refresh(self, item):
        return item


class ConversationServiceTests(unittest.TestCase):
    def setUp(self):
        self.user = User(id=uuid.uuid4(), name="Test User", email="test.user@example.test")
        self.agent = Agent(id=uuid.uuid4(), name="Supervisor", agent_type="supervisor", description="Test", status="active", configuration={})
        self.db = FakeSession({(User, self.user.id): self.user, (Agent, self.agent.id): self.agent})

    def test_existing_user_creates_persisted_conversation(self):
        conversation = create(self.db, "Valid conversation", self.user.id, self.agent.id)
        self.assertEqual(conversation.user_id, self.user.id)
        self.assertEqual(conversation.agent_id, self.agent.id)
        self.assertIn(conversation, self.db.added)
        self.assertIsNotNone(conversation.id)

    def test_missing_user_is_rejected_before_insert(self):
        with self.assertRaisesRegex(ConversationReferenceNotFound, "User not found"):
            create(self.db, "Invalid conversation", uuid.uuid4(), self.agent.id)
        self.assertEqual(self.db.added, [])

    def test_route_maps_missing_user_to_http_404(self):
        with patch("app.api.routes.conversations.create", side_effect=ConversationReferenceNotFound("User not found")):
            with self.assertRaises(HTTPException) as raised:
                create_conversation(ConversationCreate(title="Invalid", user_id=uuid.uuid4()), self.db, SimpleNamespace(id=uuid.uuid4()))
        self.assertEqual(raised.exception.status_code, 404)
        self.assertEqual(raised.exception.detail, "User not found")
