import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import HTTPException

from app.api.routes import approvals, conversations, documents
from app.schemas import ApprovalDecision, ConversationCreate
from app.services.approval_service import decide


class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.owner = SimpleNamespace(id=uuid.uuid4())
        self.other = SimpleNamespace(id=uuid.uuid4())

    def refresh_query(self,db):
        query=db.query.return_value.join.return_value.join.return_value.filter.return_value
        query.populate_existing.return_value=query

    def test_conversation_creation_uses_authenticated_identity(self):
        with patch.object(conversations, "create", return_value=object()) as create:
            conversations.create_conversation(ConversationCreate(title="test", user_id=self.other.id), Mock(), self.owner)
        self.assertEqual(create.call_args.args[2], self.owner.id)

    def test_document_query_rejects_mismatched_owner(self):
        with patch.object(documents, "get_document_for_user") as lookup:
            with self.assertRaises(HTTPException) as raised:
                documents.get_document(uuid.uuid4(), self.other.id, Mock(), self.owner)
        self.assertEqual(raised.exception.status_code, 404)
        lookup.assert_not_called()

    def test_approval_rejects_unowned_before_decision(self):
        db = Mock()
        self.refresh_query(db)
        db.query.return_value.join.return_value.join.return_value.filter.return_value.with_for_update.return_value.one_or_none.return_value = None
        with self.assertRaises(HTTPException) as raised:
            decide(db, uuid.uuid4(), True, self.owner.id)
        self.assertEqual(raised.exception.status_code, 404)
        db.commit.assert_not_called()
        db.rollback.assert_called_once()

    def test_approval_uses_authenticated_actor(self):
        query = Mock()
        query.filter.return_value.one_or_none.return_value = object()
        with patch.object(approvals, "owned", return_value=query), patch.object(approvals, "decide") as decide:
            approvals.approve(uuid.uuid4(), ApprovalDecision(approved_by="imposter"), Mock(), self.owner)
        self.assertEqual(decide.call_args.args[3], self.owner.id)

    def test_locked_pending_approval_updates_task_and_actor(self):
        db = Mock()
        self.refresh_query(db)
        item = SimpleNamespace(status="pending", task_id=uuid.uuid4(), action_type="send_email", approved_by=None, rejection_reason=None)
        task = SimpleNamespace(status="awaiting_approval", result=None)
        db.query.return_value.join.return_value.join.return_value.filter.return_value.with_for_update.return_value.one_or_none.return_value = item
        db.get.return_value = task
        self.assertIs(decide(db, uuid.uuid4(), True, self.owner.id), item)
        self.assertEqual(item.approved_by, str(self.owner.id))
        self.assertEqual(item.status, "approved")
        self.assertEqual(task.status, "awaiting_execution")
        self.assertEqual(task.result["execution"], "not_executed")
        db.commit.assert_called_once()

    def test_decided_approval_returns_conflict_and_rolls_back(self):
        db = Mock()
        self.refresh_query(db)
        item = SimpleNamespace(status="approved")
        db.query.return_value.join.return_value.join.return_value.filter.return_value.with_for_update.return_value.one_or_none.return_value = item
        with self.assertRaises(HTTPException) as raised:
            decide(db, uuid.uuid4(), False, self.owner.id)
        self.assertEqual(raised.exception.status_code, 409)
        db.commit.assert_not_called()
        db.rollback.assert_called_once()


if __name__ == "__main__": unittest.main()
