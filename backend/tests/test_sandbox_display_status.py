import unittest
from app.api.routes.sandbox_workflows import displayed_status


class SandboxDisplayStatusTests(unittest.TestCase):
    def test_durable_job_state_overrides_stale_awaiting_approval(self):
        for job, expected in [('pending','queued'),('processing','processing'),('failed','failed'),('cancelled','cancelled')]:
            with self.subTest(job=job):
                self.assertEqual(displayed_status('awaiting_approval','approved',job),expected)

    def test_terminal_and_pending_states(self):
        self.assertEqual(displayed_status('completed','approved','completed'),'completed')
        self.assertEqual(displayed_status('awaiting_approval','rejected',None),'rejected')
        self.assertEqual(displayed_status('awaiting_approval','pending',None),'awaiting_approval')
