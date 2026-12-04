import unittest
from uuid import uuid4
from unittest.mock import Mock
from pydantic import ValidationError
from app.tools.sandbox_registry import CREATE_LEAD, execute_tool


class SandboxRegistryTests(unittest.TestCase):
    def test_unknown_mode_and_permission_fail_closed(self):
        context={"db":Mock(),"owner":uuid4(),"workflow_id":uuid4(),"payload":{}}
        for name,mode,permissions in (("unknown","SANDBOX",frozenset()),(CREATE_LEAD.name,"LIVE",frozenset({CREATE_LEAD.permission})),(CREATE_LEAD.name,"SANDBOX",frozenset())):
            with self.subTest(name=name,mode=mode), self.assertRaises(PermissionError):
                execute_tool(name=name,mode=mode,permissions=permissions,**context)

    def test_invalid_arguments_fail_before_execution(self):
        db=Mock()
        with self.assertRaises(ValidationError):
            execute_tool(db,name=CREATE_LEAD.name,mode="SANDBOX",permissions=frozenset({CREATE_LEAD.permission}),owner=uuid4(),workflow_id=uuid4(),payload={"company":"x","user_id":str(uuid4())})
        db.execute.assert_not_called()


if __name__ == "__main__": unittest.main()
