import unittest
from types import SimpleNamespace
from app.graph.evidence import evidence_inputs
from app.agents.planning import ExecutionPlan
from pydantic import ValidationError
from app.tools.crm_tools import SearchLeads
from app.tools.support_tools import ClassifySupportTicket


class EvidenceExecutionTests(unittest.TestCase):
    def test_empty_records_skip_and_nonempty_records_bind_actual_identity(self):
        step=SimpleNamespace(tool='classify_support_ticket',depends_on=['tickets'],requires_records_from=[])
        rows={'tickets':{'tool_name':'list_open_support_tickets','status':'completed','output':{'mode':'SANDBOX','records':[]}}}
        self.assertEqual(evidence_inputs(step,rows)[1],'required_records_absent')
        rows['tickets']['output']['records']=[{'id':'ticket-fixture','description':'Service outage'}]
        payload,reason=evidence_inputs(step,rows)
        self.assertIsNone(reason)
        output=ClassifySupportTicket().run(payload)
        self.assertEqual(output['classifications'][0]['ticket_id'],'ticket-fixture')
        self.assertEqual(output['classifications'][0]['urgency'],'urgent')
        self.assertEqual(output['provenance']['record_ids'],['ticket-fixture'])
        self.assertEqual(output['mode'],'SANDBOX_DERIVED')

    def test_skips_propagate_to_tools_but_allow_supervisor_review(self):
        rows={'tickets':{'status':'skipped','output':{}}}
        step=SimpleNamespace(tool='classify_support_ticket',depends_on=['tickets'],requires_records_from=[])
        self.assertEqual(evidence_inputs(step,rows)[1],'dependency_unavailable')
        step.tool=None
        self.assertEqual(evidence_inputs(step,rows),({},None))

    def test_mock_search_is_labeled_and_not_a_sandbox_record_source(self):
        self.assertEqual(SearchLeads().run({})['mode'],'MOCK')
        rows={'leads':{'status':'completed','tool_name':'list_sandbox_leads','output':{'mode':'SANDBOX','records':[{'id':'lead-fixture'}]}}}
        step=SimpleNamespace(tool='search_leads',depends_on=['leads'],requires_records_from=[])
        self.assertEqual(evidence_inputs(step,rows)[1],'mock_search_not_applicable_to_sandbox_records')

    def test_explicit_record_requirements_must_reference_prior_read_dependencies(self):
        with self.assertRaises(ValidationError):
            ExecutionPlan.model_validate({'objective':'Read','steps':[{'step_id':'classify','agent':'support','description':'Classify','tool':'classify_support_ticket','requires_records_from':['missing']}]})
