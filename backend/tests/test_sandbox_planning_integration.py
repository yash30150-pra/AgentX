"""Isolated PostgreSQL test of model-selected sandbox workflow execution."""
import json
import os
import unittest
import uuid
from unittest.mock import patch
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker
from app.agents.sandbox_planning import CRM_ONLY_STEPS, EXPECTED_STEPS
from app.core.database import get_engine
from app.models import Approval, SandboxLead, SandboxWorkflow, User
from app.services.approval_service import decide
from app.services.sandbox_job_service import run_one
from app.services.sandbox_workflow_service import create_workflow


@unittest.skipUnless(os.environ.get("AGENTX_ISOLATED_POSTGRES_TESTS")=="1","Requires explicitly enabled isolated PostgreSQL")
class SandboxPlanningIntegrationTests(unittest.TestCase):
    def test_model_selected_plan_executes_only_after_owner_approval(self):
        self.verify_approved_plan("Research a synthetic sales lead", EXPECTED_STEPS)

    def test_direct_crm_plan_executes_without_fixture_research(self):
        self.verify_approved_plan("Prepare a CRM entry directly", CRM_ONLY_STEPS)

    def verify_approved_plan(self, objective, steps):
        if os.environ.get("APP_ENV")!="test": raise RuntimeError("Test mode required")
        engine=get_engine(); url=engine.url
        if (url.host,url.port,url.database,url.username)!=("127.0.0.1",5433,"agentx_test","agentx_test"):
            raise RuntimeError("Unexpected test database target")
        with engine.connect() as conn:
            if tuple(conn.execute(text("select current_database(),current_user")).one())!=("agentx_test","agentx_test"):
                raise RuntimeError("Unexpected test database identity")
            if conn.execute(text("select version_num from alembic_version")).scalar_one()!="20261204_02":
                raise RuntimeError("Unexpected test schema")
        factory=sessionmaker(engine,expire_on_commit=False)
        payload=json.dumps({"intent":"sales_lead","objective":objective,"steps":steps})
        with factory() as db:
            user=User(name="Planning test",email=f"{uuid.uuid4()}@example.test"); db.add(user); db.commit(); owner=user.id
            with patch("app.agents.sandbox_planning.generate_response",return_value=("synthetic-model",payload)):
                workflow=create_workflow(db,owner,objective,"Planning Fixture",planning_mode="gemini")
            workflow_id,approval_id=workflow.id,workflow.approval_id
            self.assertEqual(workflow.plan[0]["result"]["mode"],"gemini")
            self.assertEqual(workflow.plan[0]["mode"],"gemini")
            self.assertEqual([row["id"] for row in workflow.plan[1:]], [step["step_id"] for step in steps])
            self.assertEqual(db.get(Approval,approval_id).status,"pending")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id).count(),0)
            decide(db,approval_id,True,owner)
        self.assertTrue(run_one(factory,workflow_id=workflow_id))
        with factory() as db:
            self.assertEqual(db.get(SandboxWorkflow,workflow_id).status,"completed")
            self.assertEqual(db.query(SandboxLead).filter_by(workflow_id=workflow_id,user_id=owner).one().company,"Planning Fixture")


if __name__ == "__main__": unittest.main()
