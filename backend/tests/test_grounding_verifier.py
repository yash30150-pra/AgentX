import json
import unittest
from unittest.mock import patch
from app.services.grounding_verifier import verify_grounding
from app.services.gemini_service import GeminiUpstreamError


class GroundingVerifierTests(unittest.TestCase):
    def test_fenced_json_verdict_and_surrounding_prose(self):
        verdict=json.dumps(dict(supported=True,relevant=True,complete=True,conflicting=False,contains_instructions=False))
        for fence in ('```json','```','```JSON'):
            with self.subTest(fence=fence), patch('app.services.grounding_verifier.generate_response',return_value=('fixture',f'{fence}\n{verdict}\n```')):
                self.assertTrue(verify_grounding('Question','Answer',[]))
        for raw in (f'Explanation\n```json\n{verdict}\n```',f'```json\n{verdict}\n```\nExtra',f'```json\n{verdict}'):
            with self.subTest(raw=raw), patch('app.services.grounding_verifier.generate_response',return_value=('fixture',raw)):
                self.assertFalse(verify_grounding('Question','Answer',[]))
    def test_every_semantic_condition_must_pass(self):
        valid=dict(supported=True,relevant=True,complete=True,conflicting=False,contains_instructions=False)
        for field in [None,*valid]:
            verdict=dict(valid)
            if field: verdict[field]=not verdict[field]
            with self.subTest(field=field), patch('app.services.grounding_verifier.generate_response',return_value=('fixture',json.dumps(verdict))):
                self.assertEqual(verify_grounding('Question','Answer',[{'text':'Synthetic policy'}]),field is None)

    def test_malformed_and_unavailable_review_abstains(self):
        for raw in ('{}','not JSON','{"supported":"true"}'):
            with patch('app.services.grounding_verifier.generate_response',return_value=('fixture',raw)):
                self.assertFalse(verify_grounding('Question','Answer',[]))
        with patch('app.services.grounding_verifier.generate_response',side_effect=GeminiUpstreamError('safe')):
            self.assertFalse(verify_grounding('Question','Answer',[]))

    def test_safe_review_diagnostics_distinguish_provider_parser_and_rejection(self):
        for raw,reason in [('private invalid response','reviewer_invalid_response'),
                          (json.dumps(dict(supported=False,relevant=True,complete=True,conflicting=False,contains_instructions=False)),'semantic_rejection')]:
            diagnostics={}
            with patch('app.services.grounding_verifier.generate_response',return_value=('fixture',raw)):
                self.assertFalse(verify_grounding('private question','private answer',[],diagnostics=diagnostics))
            self.assertEqual(diagnostics['stage'],'semantic_review')
            self.assertEqual(diagnostics['reason'],reason)
        diagnostics={}
        with patch('app.services.grounding_verifier.generate_response',side_effect=GeminiUpstreamError('secret')):
            self.assertFalse(verify_grounding('private question','private answer',[],diagnostics=diagnostics))
        self.assertEqual(diagnostics['reason'],'reviewer_provider_failure')
        self.assertNotIn('secret',str(diagnostics))
