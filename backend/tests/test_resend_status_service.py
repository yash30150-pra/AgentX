import unittest
from types import SimpleNamespace
from uuid import uuid4
import httpx
from pydantic import SecretStr
from app.services.resend_status_service import ResendStatusError, retrieve_status


class ResendStatusTests(unittest.TestCase):
    def setUp(self):
        self.email_id=uuid4(); self.key=SecretStr("test-provider-secret"); self.enabled=SimpleNamespace(resend_status_enabled=True)

    def test_read_only_response_returns_only_safe_status(self):
        def handler(request):
            self.assertEqual(request.method,"GET")
            self.assertEqual(request.url.host,"api.resend.com")
            self.assertEqual(request.headers["authorization"],"Bearer test-provider-secret")
            return httpx.Response(200,json={"id":str(self.email_id),"last_event":"delivered","to":["private@example.test"],"text":"private content"})
        result=retrieve_status(self.email_id,credential=self.key,settings=self.enabled,transport=httpx.MockTransport(handler))
        self.assertEqual(result.event,"delivered")
        self.assertNotIn("private",repr(result))
        self.assertNotIn("secret",repr(result))

    def test_disabled_or_invalid_input_never_calls_provider(self):
        transport=httpx.MockTransport(lambda request:self.fail("Unexpected network call"))
        with self.assertRaises(ResendStatusError) as raised:
            retrieve_status(self.email_id,credential=self.key,settings=SimpleNamespace(resend_status_enabled=False),transport=transport)
        self.assertEqual(raised.exception.code,"status_disabled")
        with self.assertRaises(ResendStatusError):
            retrieve_status("not-a-uuid",credential=self.key,settings=self.enabled,transport=transport)

    def test_http_failures_are_safe_and_not_retried(self):
        for status,expected in ((401,"authentication_failed"),(404,"not_found"),(429,"rate_limited"),(503,"provider_unavailable"),(302,"provider_error")):
            calls=[]
            def handler(request):
                calls.append(1); return httpx.Response(status,text="private provider body")
            with self.subTest(status=status),self.assertRaises(ResendStatusError) as raised:
                retrieve_status(self.email_id,credential=self.key,settings=self.enabled,transport=httpx.MockTransport(handler))
            self.assertEqual(raised.exception.code,expected)
            self.assertNotIn("private",str(raised.exception)); self.assertEqual(len(calls),1)

    def test_timeout_malformed_and_mismatched_ids_fail_safely(self):
        def timeout(request): raise httpx.ReadTimeout("private timeout",request=request)
        transports=[httpx.MockTransport(timeout),httpx.MockTransport(lambda req:httpx.Response(200,text="invalid")),httpx.MockTransport(lambda req:httpx.Response(200,json={"id":str(uuid4()),"last_event":"sent"})),httpx.MockTransport(lambda req:httpx.Response(200,content=b"x"*(64*1024+1)))]
        for transport in transports:
            with self.assertRaises(ResendStatusError) as raised:
                retrieve_status(self.email_id,credential=self.key,settings=self.enabled,transport=transport)
            self.assertNotIn("private",str(raised.exception))

    def test_unknown_provider_event_is_not_exposed(self):
        transport=httpx.MockTransport(lambda req:httpx.Response(200,json={"id":str(self.email_id),"last_event":"private-provider-value"}))
        self.assertEqual(retrieve_status(self.email_id,credential=self.key,settings=self.enabled,transport=transport).event,"unknown")


if __name__ == "__main__": unittest.main()
