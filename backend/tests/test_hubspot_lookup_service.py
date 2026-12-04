import unittest

import httpx
from pydantic import SecretStr

from app.services.hubspot_lookup_service import HubSpotLookupError, lookup_company


class HubSpotLookupTests(unittest.TestCase):
    def setUp(self):
        self.key = SecretStr("synthetic-provider-secret")

    def test_read_only_company_lookup(self):
        def handler(request):
            self.assertEqual(request.method, "GET")
            self.assertEqual(str(request.url), "https://api.hubapi.com/crm/v3/objects/companies/42?properties=name%2Cdomain")
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-provider-secret")
            return httpx.Response(200, json={"id": "42", "properties": {"name": "Example", "domain": "example.test", "secret": "private"}})
        result = lookup_company("42", credential=self.key, enabled=True, transport=httpx.MockTransport(handler))
        self.assertEqual((result.company_id, result.name, result.domain), ("42", "Example", "example.test"))
        self.assertNotIn("private", repr(result))
        self.assertNotIn("secret", repr(result))

    def test_disabled_invalid_id_and_invalid_credential_make_no_request(self):
        transport = httpx.MockTransport(lambda request: self.fail("Unexpected network request"))
        for company_id, credential, enabled in (("42", self.key, False), ("../42", self.key, True), ("42", "key", True), ("42", SecretStr("bad\nkey"), True)):
            with self.subTest(company_id=company_id), self.assertRaises(HubSpotLookupError):
                lookup_company(company_id, credential=credential, enabled=enabled, transport=transport)

    def test_http_failures_are_safe_and_not_retried(self):
        for status, expected in ((401, "authentication_failed"), (403, "authentication_failed"), (404, "not_found"), (429, "rate_limited"), (503, "provider_unavailable"), (302, "provider_error")):
            calls = []
            def handler(request):
                calls.append(1)
                return httpx.Response(status, text="private provider response")
            with self.subTest(status=status), self.assertRaises(HubSpotLookupError) as raised:
                lookup_company("42", credential=self.key, enabled=True, transport=httpx.MockTransport(handler))
            self.assertEqual(raised.exception.code, expected)
            self.assertNotIn("private", str(raised.exception))
            self.assertEqual(len(calls), 1)

    def test_timeout_and_invalid_responses_fail_safely(self):
        def timeout(request):
            raise httpx.ReadTimeout("private timeout", request=request)
        transports = [httpx.MockTransport(timeout), httpx.MockTransport(lambda req: httpx.Response(200, text="invalid")),
                      httpx.MockTransport(lambda req: httpx.Response(200, json={"id": "43", "properties": {}})),
                      httpx.MockTransport(lambda req: httpx.Response(200, content=b"x" * (64 * 1024 + 1))),
                      httpx.MockTransport(lambda req: httpx.Response(200, json={"id": "42", "properties": {"name": ["invalid"]}}))]
        for transport in transports:
            with self.assertRaises(HubSpotLookupError) as raised:
                lookup_company("42", credential=self.key, enabled=True, transport=transport)
            self.assertNotIn("private", str(raised.exception))
            self.assertNotIn("synthetic", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
