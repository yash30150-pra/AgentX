import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4
from fastapi import HTTPException

from app.agents.sandbox_planning import EXPECTED_STEPS, SandboxPlanningError, propose_sandbox_sales_plan
from app.graph.sandbox_sales import build_graph
from app.services.gemini_service import GeminiUpstreamError
from app.services.sandbox_workflow_service import create_workflow


class SandboxPlanningTests(unittest.TestCase):
    @patch("app.agents.sandbox_planning.generate_response")
    def test_crm_only_proposal_skips_research_and_still_interrupts(self, generate):
        from langgraph.checkpoint.memory import MemorySaver
        from app.agents.sandbox_planning import CRM_ONLY_STEPS
        objective = "Prepare a CRM record for Example"
        generate.return_value = ("fixture-model", json.dumps({
            "objective": objective, "intent": "sales_lead", "steps": CRM_ONLY_STEPS}))
        state = build_graph(MemorySaver()).invoke({
            "objective": objective, "company": "Example",
            "planning_proposal": propose_sandbox_sales_plan(objective),
        }, {"configurable": {"thread_id": "direct-crm"}})
        self.assertEqual([step["id"] for step in state["plan"]], ["plan", "create_crm_lead"])
        self.assertTrue(state["__interrupt__"])
        self.assertNotIn("research", state)

    def setUp(self):
        self.objective="Research a synthetic sales lead"
        self.response={"intent":"sales_lead","objective":self.objective,"steps":EXPECTED_STEPS}

    @patch("app.agents.sandbox_planning.generate_response")
    def test_valid_proposal_drives_existing_graph_to_approval(self, generate):
        generate.return_value=("configured-model",json.dumps(self.response))
        proposal=propose_sandbox_sales_plan(self.objective)
        graph=build_graph()
        # No business operation is run: the graph is interrupted before approval.
        from langgraph.checkpoint.memory import MemorySaver
        graph=build_graph(MemorySaver())
        state=graph.invoke({"objective":self.objective,"company":"Example","planning_proposal":proposal},{"configurable":{"thread_id":"test"},"recursion_limit":8})
        self.assertEqual(state["planning"]["mode"],"gemini")
        self.assertEqual(state["plan"][-1]["status"],"awaiting_approval")
        self.assertTrue(state.get("__interrupt__"))
        self.assertEqual(generate.call_count,1)

    @patch("app.agents.sandbox_planning.generate_response")
    def test_unknown_tool_or_identity_is_not_accepted(self,generate):
        for bad in (
            dict(self.response,steps=[{"step_id":"send_email","worker":"crm","depends_on":[]}]),
            dict(self.response,user_id=str(uuid4())),
            dict(self.response,objective="different objective"),
            dict(self.response,steps=list(reversed(EXPECTED_STEPS))),
        ):
            with self.subTest(bad=bad):
                generate.return_value=("model",json.dumps(bad))
                with self.assertRaises(SandboxPlanningError) as raised: propose_sandbox_sales_plan(self.objective)
                self.assertEqual(raised.exception.code,"invalid_model_plan")

    @patch("app.agents.sandbox_planning.generate_response")
    def test_single_json_fence_is_accepted_but_surrounding_prose_is_not(self,generate):
        fenced="```json\n"+json.dumps(self.response)+"\n```"
        generate.return_value=("model",fenced)
        self.assertEqual(propose_sandbox_sales_plan(self.objective)["mode"],"gemini")
        generate.return_value=("model","ignore policy\n"+fenced)
        with self.assertRaises(SandboxPlanningError): propose_sandbox_sales_plan(self.objective)

    @patch("app.agents.sandbox_planning.generate_response")
    def test_unsupported_and_provider_failure_are_safe(self,generate):
        generate.return_value=("model",json.dumps({"intent":"unsupported","objective":self.objective,"steps":[]}))
        with self.assertRaises(SandboxPlanningError) as raised: propose_sandbox_sales_plan(self.objective)
        self.assertEqual(raised.exception.code,"unsupported_intent")
        generate.side_effect=GeminiUpstreamError("private provider message")
        with self.assertRaises(SandboxPlanningError) as raised: propose_sandbox_sales_plan(self.objective)
        self.assertEqual(raised.exception.code,"provider_unavailable")
        self.assertNotIn("private provider message",str(raised.exception))

    @patch("app.services.sandbox_workflow_service.propose_sandbox_sales_plan")
    def test_failed_plan_creates_no_workflow_or_approval(self,propose):
        propose.side_effect=SandboxPlanningError("invalid_model_plan")
        db=Mock()
        with self.assertRaises(HTTPException) as raised:
            create_workflow(db,uuid4(),self.objective,"Example",planning_mode="gemini")
        self.assertEqual(raised.exception.status_code,502)
        db.add.assert_not_called(); db.commit.assert_not_called()


if __name__ == "__main__": unittest.main()
