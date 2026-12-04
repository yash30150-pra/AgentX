import unittest
from fastapi.testclient import TestClient
from app.main import app


class RequestLoggingTests(unittest.TestCase):
    def test_log_and_response_id_match_without_leaking_unmatched_url(self):
        with self.assertLogs("agentx.http", level="INFO") as captured:
            response = TestClient(app).get("/sensitive-example?token=private-example",
                                           headers={"X-Request-ID": "client-controlled"})
        identifier = response.headers["X-Request-ID"]
        self.assertRegex(identifier, r"^[a-f0-9]{32}$")
        line = captured.output[-1]
        self.assertIn(identifier, line)
        self.assertIn("route=unmatched status=404", line)
        self.assertNotIn("example", line)
