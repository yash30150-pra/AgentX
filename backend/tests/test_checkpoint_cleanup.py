import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import UUID, uuid4
from app.services.checkpoint_cleanup_service import clean_isolated_orphans


class CheckpointCleanupTests(unittest.TestCase):
    def test_remote_target_is_rejected_before_connecting(self):
        engine=MagicMock()
        engine.url=SimpleNamespace(host='remote',port=5432,database='production',username='owner')
        with self.assertRaises(ValueError): clean_isolated_orphans(engine,apply=True)
        engine.begin.assert_not_called()

    def test_dry_run_and_apply_use_only_old_valid_threads(self):
        for apply in (False,True):
            engine=MagicMock()
            engine.url=SimpleNamespace(host='127.0.0.1',port=5433,database='agentx_test',username='agentx_test')
            conn=engine.begin.return_value.__enter__.return_value
            old=str(uuid4())
            rows=[(old,[(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()]),
                  (str(uuid4()),[datetime.now(timezone.utc).isoformat()]),('invalid',['bad'])]
            def execute(statement,params=None):
                result=MagicMock()
                result.one.return_value=('agentx_test','agentx_test')
                result.all.return_value=rows
                return result
            conn.execute.side_effect=execute
            result=clean_isolated_orphans(engine,apply=apply,thread_ids=[UUID(old)] if apply else None)
            self.assertEqual(result,{'eligible_threads':1,'deleted_threads':int(apply)})
            deletes=[call for call in conn.execute.call_args_list if str(call.args[0]).startswith('DELETE')]
            self.assertEqual(len(deletes),3 if apply else 0)
            for call in deletes: self.assertEqual(call.args[1],{'ids':[old]})
