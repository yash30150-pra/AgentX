import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.services import gemini_service


class ProviderError(Exception):
    def __init__(self, status_code, code, category=None, retry_after=None):
        self.status_code = status_code
        self.code = code
        self.category = category
        self.response = SimpleNamespace(headers={"Retry-After": retry_after} if retry_after else {})
        super().__init__("provider message containing secret-api-key and customer content")


class GeminiServiceTests(unittest.TestCase):
    def test_planner_schema_is_forwarded_without_changing_ordinary_generation(self):
        from unittest.mock import MagicMock
        client=MagicMock()
        client.models.generate_content.return_value=SimpleNamespace(text='{}')
        schema={'type':'object','properties':{}}
        with patch.object(gemini_service,'get_settings',return_value=SimpleNamespace(gemini_api_key='synthetic',gemini_model='fixture')),patch.object(gemini_service.genai,'Client',return_value=client):
            gemini_service.generate_response('Synthetic plan',response_schema=schema)
            config=client.models.generate_content.call_args.kwargs['config']
            self.assertEqual(config.response_mime_type,'application/json')
            self.assertEqual(config.response_json_schema,schema)
            gemini_service.generate_response('Ordinary generation')
            self.assertNotIn('config',client.models.generate_content.call_args.kwargs)
    def setUp(self):
        self.settings = SimpleNamespace(gemini_api_key="test-key-not-for-logs", gemini_model="test-model")

    def test_logs_safe_retryable_provider_diagnostics(self):
        error = ProviderError(429, "RESOURCE_EXHAUSTED", "RATE_LIMIT", "30")
        with patch.object(gemini_service, "get_settings", return_value=self.settings), patch.object(gemini_service.genai, "Client", side_effect=error), patch.object(gemini_service.logger, "warning") as warning:
            with self.assertRaisesRegex(gemini_service.GeminiUpstreamError, "Gemini request failed"):
                gemini_service.generate_response("sensitive customer content")
        details = warning.call_args.kwargs["extra"]["gemini_failure"]
        self.assertEqual(details["exception_type"], "ProviderError")
        self.assertEqual(details["http_status"], 429)
        self.assertEqual(details["provider_code"], "RESOURCE_EXHAUSTED")
        self.assertEqual(details["provider_category"], "RATE_LIMIT")
        self.assertEqual(details["retry_after"], "30")
        self.assertTrue(details["retryable"])
        self.assertNotIn("sensitive customer content", repr(warning.call_args))
        self.assertNotIn("test-key-not-for-logs", repr(warning.call_args))

    def test_permanent_provider_failure_is_logged_without_retry(self):
        error = ProviderError(400, "INVALID_ARGUMENT", "BAD_REQUEST")
        with patch.object(gemini_service, "get_settings", return_value=self.settings), patch.object(gemini_service.genai, "Client", side_effect=error) as client, patch.object(gemini_service.logger, "warning") as warning:
            with self.assertRaises(gemini_service.GeminiUpstreamError):
                gemini_service.generate_response("normal prompt")
        self.assertEqual(client.call_count, 1)
        self.assertFalse(warning.call_args.kwargs["extra"]["gemini_failure"]["retryable"])

    def test_generation_uses_a_bounded_sdk_timeout(self):
        settings=SimpleNamespace(gemini_api_key="test-key",gemini_model="test-model",gemini_timeout_ms=7000)
        with patch.object(gemini_service,"get_settings",return_value=settings), patch.object(gemini_service.genai,"Client") as client:
            client.return_value.models.generate_content.return_value=SimpleNamespace(text="ready")
            self.assertEqual(gemini_service.generate_response("synthetic"),("test-model","ready"))
            self.assertEqual(client.call_args.kwargs["http_options"].timeout,7000)
            client.return_value.close.assert_called_once()

    def test_transient_failures_retry_with_bounded_backoff(self):
        settings=SimpleNamespace(gemini_api_key="test-key",gemini_model="test-model",gemini_generation_max_retries=2)
        with patch.object(gemini_service,"get_settings",return_value=settings), patch.object(gemini_service.genai,"Client") as client, patch.object(gemini_service.logger,"warning"):
            client.return_value.models.generate_content.side_effect=[ProviderError(503,"UNAVAILABLE"),ProviderError(429,"RATE_LIMIT",retry_after="30"),SimpleNamespace(text="ready")]
            delays=[]
            self.assertEqual(gemini_service.generate_response("synthetic",sleep=delays.append),("test-model","ready"))
            self.assertEqual(delays,[0.25,5.0])
            self.assertEqual(client.return_value.models.generate_content.call_count,3)

    def test_bad_request_is_never_retried(self):
        settings=SimpleNamespace(gemini_api_key="test-key",gemini_model="test-model",gemini_generation_max_retries=2)
        with patch.object(gemini_service,"get_settings",return_value=settings), patch.object(gemini_service.genai,"Client") as client, patch.object(gemini_service.logger,"warning"):
            client.return_value.models.generate_content.side_effect=ProviderError(400,"INVALID_ARGUMENT")
            delays=[]
            with self.assertRaises(gemini_service.GeminiUpstreamError): gemini_service.generate_response("synthetic",sleep=delays.append)
            self.assertEqual(delays,[])
            self.assertEqual(client.return_value.models.generate_content.call_count,1)

    def test_arbitrary_provider_fields_are_not_logged_as_codes(self):
        error=ProviderError(400,"APIKEY_secret123",category="customer private content",retry_after="secret-token")
        details=gemini_service._gemini_failure_details(error)
        self.assertIsNone(details["provider_code"])
        self.assertIsNone(details["provider_category"])
        self.assertIsNone(details["retry_after"])


if __name__ == "__main__":
    unittest.main()
