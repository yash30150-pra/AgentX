import unittest
from app.agents.supervisor import route_intent
from app.graph.workflow import workflow
from app.models import Approval, Task

class PhaseTwoTests(unittest.TestCase):
 def test_routes_specialists(self):
  self.assertEqual(route_intent("qualify this sales lead"),"sales")
  self.assertEqual(route_intent("I need help with a refund"),"support")
  self.assertEqual(route_intent("what can you do"),"supervisor")
  self.assertEqual(route_intent("Hello EDITH, introduce yourself and explain how you can help my business"),"supervisor")
  self.assertEqual(route_intent("A customer complaint needs a refund"),"support")
  self.assertEqual(route_intent("How should we improve sales revenue?"),"sales")
 def test_workflow(self):
  result=workflow.invoke({"message":"support ticket about an outage","iterations":0})
  self.assertEqual(result["route"],"support")
  self.assertIn("response",result["result"])
 def test_models_have_tablenames(self):
  self.assertEqual(Task.__tablename__,"tasks"); self.assertEqual(Approval.__tablename__,"approvals")

if __name__ == "__main__": unittest.main()
