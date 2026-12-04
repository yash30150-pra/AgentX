import base64
import json
import time
import unittest
import httpx
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi import HTTPException

from app.core.authentication import AuthenticatedIdentity, get_authenticated_identity, get_current_user, verify_supabase_token


def token(claims):
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{payload}.signature"


class Client:
    def __init__(self, response): self.response = response
    def __enter__(self): return self
    def __exit__(self, *_args): pass
    def get(self, *_args, **_kwargs): return self.response


class AuthenticationTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(supabase_url="https://auth.example.test", supabase_anon_key="public-test-key")
        self.user_id = uuid4()
        self.claims = {"sub": str(self.user_id), "aud": "authenticated", "iss": "https://auth.example.test/auth/v1", "exp": time.time() + 60}

    def test_missing_bearer_is_rejected(self):
        with self.assertRaises(HTTPException) as result:
            get_authenticated_identity(None, self.settings)
        self.assertEqual(result.exception.status_code, 401)

    def test_server_verified_identity_and_claim_validation(self):
        response = SimpleNamespace(status_code=200, json=lambda: {"id": str(self.user_id), "email": "user@example.test"})
        with patch("app.core.authentication.httpx.Client", return_value=Client(response)):
            self.assertEqual(verify_supabase_token(token(self.claims), self.settings).id, self.user_id)
            for field, value in (("exp", 0), ("iss", "https://wrong.test"), ("aud", "other"), ("sub", str(uuid4()))):
                claims = dict(self.claims, **{field: value})
                with self.subTest(field=field), self.assertRaises(HTTPException) as result:
                    verify_supabase_token(token(claims), self.settings)
                self.assertEqual(result.exception.status_code, 401)

    def test_unverified_token_never_becomes_identity(self):
        response = SimpleNamespace(status_code=401)
        with patch("app.core.authentication.httpx.Client", return_value=Client(response)):
            with self.assertRaises(HTTPException) as result:
                verify_supabase_token(token(self.claims), self.settings)
        self.assertEqual(result.exception.status_code, 401)

    def test_missing_configuration_is_service_error(self):
        with self.assertRaises(HTTPException) as result:
            verify_supabase_token(token(self.claims), SimpleNamespace(supabase_url=None, supabase_anon_key=None))
        self.assertEqual(result.exception.status_code, 503)

    def test_provider_timeout_and_outage_fail_closed_without_token_leak(self):
        sensitive_token = token(self.claims)
        with patch("app.core.authentication.httpx.Client", side_effect=httpx.ConnectTimeout("private provider detail")):
            with self.assertRaises(HTTPException) as raised:
                verify_supabase_token(sensitive_token, self.settings)
        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn(sensitive_token, raised.exception.detail)
        response = SimpleNamespace(status_code=503)
        with patch("app.core.authentication.httpx.Client", return_value=Client(response)):
            with self.assertRaises(HTTPException) as raised:
                verify_supabase_token(sensitive_token, self.settings)
        self.assertEqual(raised.exception.status_code, 503)

    def test_malformed_provider_response_and_token_are_rejected(self):
        response = SimpleNamespace(status_code=200, json=lambda: {})
        with patch("app.core.authentication.httpx.Client", return_value=Client(response)):
            for candidate in (token(self.claims), "not-a-token"):
                with self.subTest(candidate=candidate), self.assertRaises(HTTPException) as raised:
                    verify_supabase_token(candidate, self.settings)
                self.assertEqual(raised.exception.status_code, 401)

    def test_oversized_token_is_rejected_before_external_call(self):
        with patch("app.core.authentication.httpx.Client") as client:
            with self.assertRaises(HTTPException) as raised:
                verify_supabase_token("x" * 16385, self.settings)
        self.assertEqual(raised.exception.status_code, 401)
        client.assert_not_called()

    def test_nonfinite_boolean_and_expired_claims_fail_closed(self):
        response=SimpleNamespace(status_code=200,json=lambda:{"id":str(self.user_id),"email":"user@example.test"})
        with patch("app.core.authentication.httpx.Client",return_value=Client(response)):
            for expiry in (True,float("nan"),float("inf"),time.time()-1):
                with self.subTest(expiry=expiry), self.assertRaises(HTTPException) as raised:
                    verify_supabase_token(token(dict(self.claims,exp=expiry)),self.settings)
                self.assertEqual(raised.exception.status_code,401)

    def test_provisioning_only_returns_user_matched_by_subject(self):
        user = SimpleNamespace(id=uuid4(), supabase_subject=self.user_id)
        query = SimpleNamespace(one_or_none=lambda: user)
        db = SimpleNamespace(query=lambda _model: SimpleNamespace(filter_by=lambda **_filters: query))
        self.assertIs(get_current_user(AuthenticatedIdentity(self.user_id, "user@example.test"), db), user)

    def test_existing_email_conflict_does_not_link_legacy_account(self):
        query = SimpleNamespace(one_or_none=lambda: None)
        db = SimpleNamespace(query=lambda _model: SimpleNamespace(filter_by=lambda **_filters: query), execute=lambda _stmt: None, commit=lambda: None)
        with self.assertRaises(HTTPException) as result:
            get_current_user(AuthenticatedIdentity(self.user_id, "legacy@example.test"), db)
        self.assertEqual(result.exception.status_code, 409)


if __name__ == "__main__": unittest.main()
