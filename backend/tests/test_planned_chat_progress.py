import copy
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from app.agents.planning import ExecutionPlan, PlanProposal
from app.graph.planned_chat import run_chat_plan


class PlannedProgressTests(unittest.TestCase):
    def test_failure_is_persisted_and_dependent_tool_is_never_run(self):
        plan=ExecutionPlan.model_validate({'objective':'Review lead','steps':[
            {'step_id':'first','agent':'sales','description':'Review','tool':'search_leads'},
            {'step_id':'second','agent':'sales','description':'Qualify','tool':'qualify_lead','depends_on':['first']}]})
        task=SimpleNamespace(id='synthetic',result=None)
        snapshots=[]
        db=SimpleNamespace(commit=lambda:snapshots.append(copy.deepcopy(task.result)))
        calls=[]
        class FailedTool:
            requires_approval=False
            def execute(self,*args):
                calls.append(args)
                self_test.assertEqual(task.result['active_step'],'first')
                return {'status':'error'}
        self_test=self
        with patch('app.graph.planned_chat.propose_plan',return_value=PlanProposal(plan,'gemini')), patch('app.graph.planned_chat.by_type',return_value=SimpleNamespace(id='agent',status='active')), patch('app.graph.planned_chat.get_tool',return_value=FailedTool()):
            _,results,_=run_chat_plan(db,task,'Review lead',10)
        self.assertEqual(len(calls),1)
        self.assertEqual(results[0]['status'],'failed')
        self.assertEqual(results[1]['status'],'skipped')
        self.assertEqual(results[1]['skip_reason'],'dependency_unavailable')
        self.assertEqual(snapshots[-1]['execution_status'],'failed')
        self.assertEqual(snapshots[0]['execution_status'],'validating')
        self.assertEqual(snapshots[-1]['tools'],results)
