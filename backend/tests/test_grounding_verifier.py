import json
import unittest
from unittest.mock import patch
from app.services.grounding_verifier import verify_grounding
from app.services.gemini_service import GeminiUpstreamError


class GroundingVerifierTests(unittest.TestCase):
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
