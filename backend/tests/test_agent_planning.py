import json
import unittest
from unittest.mock import patch

from app.agents.planning import ExecutionPlan, propose_plan
from app.services.gemini_service import GeminiUpstreamError
from pydantic import ValidationError


class AgentPlanningTests(unittest.TestCase):
    def test_strict_fenced_plan_and_failure_diagnostics(self):
        objective='Review owned sandbox records'
        valid={'objective':objective,'steps':[{'step_id':'leads','agent':'sales','description':'Read leads','tool':'list_sandbox_leads','depends_on':[]}]}
        for output in (json.dumps(valid),'```json\n'+json.dumps(valid)+'\n```'):
            with patch('app.agents.planning.generate_response',return_value=('fixture',output)) as generation:
                result=propose_plan(objective)
            self.assertEqual(result.source,'gemini')
            self.assertIn('response_schema',generation.call_args.kwargs)
        cases=[('private invalid payload','parse_error'),
               ('Explanation\n```json\n'+json.dumps(valid)+'\n```','parse_error'),
               ('```json\n'+json.dumps(valid),'parse_error'),
               (json.dumps({**valid,'extra':'private'}),'schema_validation'),
               (json.dumps({**valid,'steps':[{**valid['steps'][0],'tool':'send_email'}]}),'unauthorized_tool'),
               (json.dumps({**valid,'steps':[{**valid['steps'][0],'depends_on':['missing']}]}),'invalid_dependencies'),
               (json.dumps({**valid,'objective':'Changed'}),'invalid_plan_bounds')]
        for output,code in cases:
            with self.subTest(code=code),patch('app.agents.planning.generate_response',return_value=('fixture',output)),self.assertLogs('app.agents.planning',level='WARNING') as logs:
                result=propose_plan(objective)
            self.assertEqual(result.failure_code,code)
            self.assertNotIn('private',str(logs.output))
            self.assertIsNone(result.plan.steps[0].tool)
    def test_planning_receives_bounded_prior_context(self):
        with patch('app.agents.planning.generate_response',return_value=('fixture','{}')) as generation:
            propose_plan('Review lead',history=[{'role':'user','text':str(index)} for index in range(12)])
        payload=json.loads(generation.call_args.args[0].split('\n',1)[1])
        self.assertEqual(len(payload['prior_context']),8)
        self.assertEqual(payload['prior_context'][0]['text'],'4')
    def test_valid_model_plan_is_parsed_without_execution(self):
        objective = "Review this sales lead"
        payload = {"objective":objective, "steps":[{"step_id":"lead", "agent":"sales", "description":"Review lead", "tool":"search_leads", "depends_on":[]}], "missing_information":[]}
        with patch("app.agents.planning.generate_response", return_value=("test-model", json.dumps(payload))):
            proposal = propose_plan(objective)
        self.assertEqual(proposal.source, "gemini")
        self.assertEqual(proposal.plan.steps[0].tool, "search_leads")

    def test_invalid_model_proposals_fail_closed_to_nonexecuting_fallback(self):
        objective = "Review this sales lead"
        for output in ("not json", json.dumps({"objective":objective,"steps":[{"step_id":"x","agent":"sales","description":"Send","tool":"send_email"}]}), json.dumps({"objective":"changed","steps":[{"step_id":"x","agent":"sales","description":"Review"}]})):
            with self.subTest(output=output), patch("app.agents.planning.generate_response", return_value=("test-model", output)):
                result = propose_plan(objective)
            self.assertEqual(result.source, "fallback")
            self.assertIsNone(result.plan.steps[0].tool)

    def test_dependencies_must_be_unique_and_earlier(self):
        data = {"objective":"test", "steps":[{"step_id":"a","agent":"sales","description":"A","depends_on":["b"]},{"step_id":"b","agent":"support","description":"B"}]}
        with self.assertRaises(ValidationError): ExecutionPlan.model_validate(data)

    def test_provider_failure_and_invalid_bounds(self):
        with patch("app.agents.planning.generate_response", side_effect=GeminiUpstreamError("safe")):
            self.assertEqual(propose_plan("customer complaint").source, "fallback")
        with self.assertRaises(ValueError): propose_plan("test", max_steps=0)


if __name__ == "__main__": unittest.main()
