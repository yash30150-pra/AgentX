import unittest
from fastapi import HTTPException
from app.services.sandbox_job_service import failure_details


class WorkerDiagnosticTests(unittest.TestCase):
    def test_permanent_and_transient_errors_are_distinct_and_sanitized(self):
        self.assertEqual(failure_details(HTTPException(409,'Sandbox approval has expired.')),(409,'approval_expired',False))
        self.assertEqual(failure_details(HTTPException(409,'Sandbox action no longer matches the approved record.')),(409,'record_version_conflict',False))
        for status in (400,401,403,404,409,422):
            value=failure_details(HTTPException(status,'private provider content and credentials'))
            self.assertFalse(value[2]);self.assertNotIn('private',str(value))
        for status in (408,429,500,502,503,504):self.assertTrue(failure_details(HTTPException(status,'private'))[2])
