import json
import unittest
from types import SimpleNamespace

import httpx
from pydantic import ValidationError

from app.services.tavily_service import TavilyError, TavilySearchInput, search_public_web


class TavilyServiceTests(unittest.TestCase):
    def setUp(self):
        self.settings=SimpleNamespace(tavily_research_enabled=True,tavily_api_key="test-secret-not-for-logs")
        self.request=TavilySearchInput(query="Synthetic company research",max_results=2)

    def test_success_is_bounded_and_labels_untrusted_sources(self):
        def handler(request):
            self.assertEqual(request.url.host,"api.tavily.com")
            self.assertEqual(request.headers["authorization"],"Bearer test-secret-not-for-logs")
            payload=json.loads(request.content)
            self.assertEqual(payload["search_depth"],"basic")
            self.assertFalse(payload["include_raw_content"])
            return httpx.Response(200,json={"results":[{"title":"Synthetic","url":"https://example.test/path?secret=private#part","content":"Public evidence"}]})
        output=search_public_web(self.request,settings=self.settings,transport=httpx.MockTransport(handler))
        self.assertEqual(output.mode,"LIVE_READ_ONLY")
        self.assertEqual(output.sources[0].url,"https://example.test/path")
        self.assertIn("untrusted",output.evidence_notice)

    def test_disabled_and_missing_config_fail_without_network(self):
        transport=httpx.MockTransport(lambda request: self.fail("Network must not be called"))
        for settings,code in ((SimpleNamespace(tavily_research_enabled=False,tavily_api_key="x"),"research_disabled"),(SimpleNamespace(tavily_research_enabled=True,tavily_api_key=None),"research_not_configured")):
            with self.subTest(code=code),self.assertRaises(TavilyError) as raised:
                search_public_web(self.request,settings=settings,transport=transport)
            self.assertEqual(raised.exception.code,code)

    def test_provider_errors_are_safe_and_are_not_retried(self):
        for status,code in ((401,"research_authentication_failed"),(429,"research_rate_limited"),(503,"research_unavailable"),(400,"research_request_failed"),(302,"research_request_failed")):
            calls=[]
            def handler(request):
                calls.append(1)
                return httpx.Response(status,text="provider secret and customer content",headers={"Location":"https://example.test"})
            with self.subTest(status=status),self.assertRaises(TavilyError) as raised:
                search_public_web(self.request,settings=self.settings,transport=httpx.MockTransport(handler))
            self.assertEqual(raised.exception.code,code)
            self.assertNotIn("secret",str(raised.exception))
            self.assertEqual(len(calls),1)

    def test_timeout_and_malformed_or_oversized_response_are_safe(self):
        def timeout(request): raise httpx.ReadTimeout("key and content",request=request)
        bad=[httpx.MockTransport(timeout),httpx.MockTransport(lambda request:httpx.Response(200,text="not json")),httpx.MockTransport(lambda request:httpx.Response(200,content=b"x"*(256*1024+1))),httpx.MockTransport(lambda request:httpx.Response(200,json={"results":[{"title":"x","url":"https://user:password@example.test/","content":"x"}]}))]
        for transport in bad:
            with self.assertRaises(TavilyError) as raised:
                search_public_web(self.request,settings=self.settings,transport=transport)
            self.assertNotIn("password",str(raised.exception))

    def test_request_validation_rejects_large_or_multiline_input(self):
        for query in ("", "x"*401, "private\nquery"):
            with self.assertRaises(ValidationError): TavilySearchInput(query=query)
        with self.assertRaises(ValidationError): TavilySearchInput(query="company",max_results=6)


if __name__ == "__main__": unittest.main()
