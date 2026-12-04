"""Mocked research API checks; no network or real provider credentials."""
import unittest
import hashlib
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.authentication import get_authenticated_identity, get_current_user
from app.main import app
from app.core.config import ProviderReadGrant
from app.services.hubspot_lookup_service import HubSpotCompany
from app.services.resend_status_service import ResendStatus
from app.services.tavily_service import TavilyError, TavilySearchOutput


class ResearchAPITests(unittest.TestCase):
    path = '/api/v1/research/search'
    payload = {'query': 'Synthetic company', 'max_results': 1, 'confirm_external_transmission': True}

    def setUp(self):
        self.user = SimpleNamespace(id=uuid4())
        app.dependency_overrides[get_authenticated_identity] = lambda: SimpleNamespace(id=uuid4())
        app.dependency_overrides[get_current_user] = lambda: self.user
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        app.dependency_overrides.pop(get_authenticated_identity, None)
        app.dependency_overrides.pop(get_current_user, None)

    def test_no_authentication_is_rejected(self):
        app.dependency_overrides.pop(get_authenticated_identity)
        app.dependency_overrides.pop(get_current_user)
        with patch('app.api.routes.research.search_public_web') as search:
            result = self.client.post(self.path, json=self.payload)
        self.assertEqual(result.status_code, 401)
        search.assert_not_called()

    def test_disabled_gate_and_missing_consent_never_call_provider(self):
        disabled = SimpleNamespace(tavily_user_search_enabled=False, tavily_research_enabled=True)
        enabled = SimpleNamespace(tavily_user_search_enabled=True, tavily_research_enabled=True)
        with patch('app.api.routes.research.search_public_web') as search:
            with patch('app.api.routes.research.get_settings', return_value=disabled):
                self.assertEqual(self.client.post(self.path, json=self.payload).status_code, 503)
            with patch('app.api.routes.research.get_settings', return_value=enabled):
                self.assertEqual(self.client.post(self.path, json={**self.payload, 'confirm_external_transmission': False}).status_code, 422)
                self.assertEqual(self.client.post(self.path, json=self.payload).status_code, 400)
            search.assert_not_called()

    def test_user_supplied_credentials_are_ephemeral_and_not_returned(self):
        enabled = SimpleNamespace(tavily_user_search_enabled=True, tavily_research_enabled=True)
        calls = []
        def fake_search(data, *, settings):
            calls.append(settings.tavily_api_key)
            return TavilySearchOutput(sources=[])
        with patch('app.api.routes.research.get_settings', return_value=enabled), patch('app.api.routes.research.search_public_web', side_effect=fake_search):
            a = self.client.post(self.path, json=self.payload, headers={'X-AgentX-Tavily-Key': 'synthetic-key-a'})
            self.user = SimpleNamespace(id=uuid4())
            b = self.client.post(self.path, json=self.payload, headers={'X-AgentX-Tavily-Key': 'synthetic-key-b'})
        self.assertEqual((a.status_code, b.status_code), (200, 200))
        self.assertEqual(calls, ['synthetic-key-a', 'synthetic-key-b'])
        self.assertNotIn('synthetic-key', a.text + b.text)
        self.assertEqual(a.headers['cache-control'], 'no-store')

    def test_provider_failure_is_sanitized(self):
        enabled = SimpleNamespace(tavily_user_search_enabled=True, tavily_research_enabled=True)
        with patch('app.api.routes.research.get_settings', return_value=enabled), patch('app.api.routes.research.search_public_web', side_effect=TavilyError('research_unavailable', 'private provider detail')):
            response = self.client.post(self.path, json=self.payload, headers={'X-AgentX-Tavily-Key': 'secret-not-returned'})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('private', response.text)
        self.assertNotIn('secret-not-returned', response.text)

    def test_record_lookup_requires_owner_record_provider_and_credential_match(self):
        key = "synthetic-provider-test"
        headers = {"X-AgentX-Provider-Key":key}
        email_id = uuid4()
        settings = SimpleNamespace(hubspot_lookup_enabled=True, resend_status_enabled=True, provider_read_grants=[])
        for provider,record in (("hubspot","123"),("resend",str(email_id))):
            settings.provider_read_grants.append(ProviderReadGrant(owner_id=self.user.id, provider=provider, record_id=record,
                credential_sha256=hashlib.sha256(key.encode()).hexdigest()))
        request = {"record_id":"123","confirm_external_transmission":True}
        path = "/api/v1/providers/hubspot/lookup"
        with patch("app.api.routes.provider_records.get_settings",return_value=settings), patch("app.api.routes.provider_records.lookup_company",return_value=HubSpotCompany("123","Example",None)) as crm, patch("app.api.routes.provider_records.retrieve_status",return_value=ResendStatus(email_id,"sent")) as email:
            self.assertEqual(self.client.post(path,json={**request,"confirm_external_transmission":False},headers=headers).status_code,422)
            self.assertEqual(self.client.post(path,json=request,headers={"X-AgentX-Provider-Key":"other"}).status_code,404)
            self.assertEqual(self.client.post(path,json={**request,"record_id":"234"},headers=headers).status_code,404)
            crm.assert_not_called()
            result=self.client.post(path,json=request,headers=headers)
            self.assertEqual(result.json()["company_id"],"123")
            self.assertEqual(result.headers["cache-control"],"no-store")
            self.assertNotIn(key,result.text)
            self.assertEqual(self.client.post("/api/v1/providers/resend/lookup",json={**request,"record_id":str(email_id)},headers=headers).json()["event"],"sent")
            self.user=SimpleNamespace(id=uuid4())
            self.assertEqual(self.client.post(path,json=request,headers=headers).status_code,404)
            crm.assert_called_once()
            email.assert_called_once()


if __name__ == '__main__':
    unittest.main()
