import unittest
from app.agents.action_intent import requests_mutation

REPORTED='Analyze the available sandbox CRM leads, identify potential sales opportunities, review open support tickets, and prepare a prioritized follow-up strategy. Do not modify any records or send emails.'


class ActionIntentTests(unittest.TestCase):
    def test_read_analysis_and_explicit_prohibitions_do_not_request_mutation(self):
        for message in (REPORTED,'Review CRM leads. Do not update CRM.','Analyze open tickets; never delete records.',"Review leads and don't send emails."):
            with self.subTest(message=message):self.assertFalse(requests_mutation(message))

    def test_positive_mutation_clause_still_requires_approval(self):
        for message in ('Send an email to this prospect','Update CRM notes','Delete this record','Modify these leads','Resolve the open tickets','Issue a refund','Do not modify records, but send emails.', 'Do not send emails. Update CRM notes.', 'Do not send emails; instead delete records'):
            with self.subTest(message=message):self.assertTrue(requests_mutation(message))
