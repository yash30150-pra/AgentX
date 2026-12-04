import unittest
from fastapi.testclient import TestClient
from app.main import app
from app.core.config import get_settings


class IdempotencyCorsTests(unittest.TestCase):
    def test_allowed_origin_can_send_idempotency_header(self):
        origin = get_settings().cors_origins[0]
        with TestClient(app) as client:
            response = client.options('/api/v1/sandbox/workflows', headers={
                'Origin': origin,
                'Access-Control-Request-Method': 'POST',
                'Access-Control-Request-Headers': 'authorization,content-type,idempotency-key',
            })
        self.assertEqual(response.status_code, 200)
        self.assertIn('idempotency-key', response.headers['access-control-allow-headers'].lower())
