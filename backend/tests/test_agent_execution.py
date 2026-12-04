import importlib
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import patch

from app.api.routes.activity import listing
from app.schemas import ChatRequest, Page
from app.tools.base import Tool
from app.tools.crm_tools import QualifyLead

agent_route = importlib.import_module("app.api.routes.agent")


class FakeSession:
    def __init__(self): self.added=[]
    def add(self,item): self.added.append(item)
    def commit(self): pass
    def rollback(self): pass


class Query:
    def __init__(self, items): self.items=items
    def join(self, *_): return self
    def filter(self, *_): return self
    def order_by(self, *_): return self
    def offset(self, *_): return self
    def limit(self, *_): return self
    def all(self): return self.items


class ActivitySession:
    def __init__(self, items): self.items=items
    def query(self, _): return Query(self.items)


class SuccessfulTool(Tool):
    name="successful_tool"; description="test"
    def run(self, payload): return {"received":payload["message"]}


class FailingTool(Tool):
    name="failing_tool"; description="test"
    def run(self, payload): raise ValueError("internal test failure")


class AgentExecutionTests(unittest.TestCase):
    def test_lead_qualification_does_not_invent_a_score(self):
        result=QualifyLead().run({"message":"qualify a lead"})
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"],"insufficient_evidence")
    def test_tool_execution_persists_correct_foreign_keys(self):
        db=FakeSession(); agent_id=uuid.uuid4(); task_id=uuid.uuid4()
        SuccessfulTool().execute(db,agent_id,task_id,{"message":"hello"})
        record=db.added[0]
        self.assertEqual(record.agent_id,agent_id); self.assertEqual(record.task_id,task_id)
        self.assertEqual(record.status,"success")
        self.assertEqual(record.output_data,{"received":"hello"})

    def test_tool_failure_is_recorded_safely(self):
        db=FakeSession(); FailingTool().execute(db,uuid.uuid4(),uuid.uuid4(),{})
        record=db.added[0]
        self.assertEqual(record.status,"failed")
        self.assertEqual(record.error_message,"Tool failed with ValueError.")
        self.assertEqual(record.output_data["error_type"],"ValueError")

    def test_activity_endpoint_returns_saved_executions(self):
        db=FakeSession(); SuccessfulTool().execute(db,uuid.uuid4(),uuid.uuid4(),{"message":"logged"})
        self.assertEqual(listing(Page(),ActivitySession(db.added),SimpleNamespace(id=uuid.uuid4())),db.added)

    def test_chat_invokes_gemini_and_registered_tools(self):
        agent=SimpleNamespace(id=uuid.uuid4()); conversation=SimpleNamespace(id=uuid.uuid4()); task=SimpleNamespace(id=uuid.uuid4(),status="running")
        tool=SuccessfulTool()
        with patch.object(agent_route.agent_service,"ensure_default_agents"), patch.object(agent_route.agent_service,"by_type",return_value=agent), patch.object(agent_route.workflow,"invoke",return_value={"route":"support","result":{"tools":["successful_tool"]}}), patch.object(agent_route.conversation_service,"create",return_value=conversation), patch.object(agent_route.conversation_service,"message"), patch.object(agent_route.task_service,"create",return_value=task), patch.object(agent_route.task_service,"finish",side_effect=lambda db,t,r:setattr(t,"status","completed")), patch.object(agent_route,"get_tool",return_value=tool), patch.object(agent_route,"generate_response",return_value=("configured-model","Gemini generated response")) as gemini:
            response=agent_route.chat(ChatRequest(message="Customer complaint about billing"),FakeSession(),SimpleNamespace(id=uuid.uuid4()))
        gemini.assert_called_once()
        self.assertEqual(response.response,"Gemini generated response")
        self.assertEqual(response.status,"completed")

    def test_sensitive_chat_still_requires_approval(self):
        agent=SimpleNamespace(id=uuid.uuid4()); conversation=SimpleNamespace(id=uuid.uuid4()); task=SimpleNamespace(id=uuid.uuid4(),status="running"); approval=SimpleNamespace(id=uuid.uuid4())
        with patch.object(agent_route.agent_service,"ensure_default_agents"), patch.object(agent_route.agent_service,"by_type",return_value=agent), patch.object(agent_route.workflow,"invoke",return_value={"route":"sales","result":{"tools":[]}}), patch.object(agent_route.conversation_service,"create",return_value=conversation), patch.object(agent_route.conversation_service,"message"), patch.object(agent_route.task_service,"create",return_value=task), patch.object(agent_route,"create_approval",return_value=approval), patch.object(agent_route,"generate_response") as gemini:
            response=agent_route.chat(ChatRequest(message="Please send email to this prospect"),FakeSession(),SimpleNamespace(id=uuid.uuid4()))
        gemini.assert_not_called()
        self.assertEqual(response.status,"awaiting_approval")
        self.assertEqual(response.approval_id,approval.id)
