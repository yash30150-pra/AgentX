"""Internal disposable-container probe. Run via deployment-smoke-test.ps1."""
import os
import json
import re
import sys
from time import monotonic, sleep

from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_engine
from app.graph.sandbox_checkpoints import checkpoint_saver
from app.models import Approval, SandboxWorkflow, Task, User
from app.services.approval_service import decide
from app.services.sandbox_workflow_service import create_workflow, verified_completed_result


def main(operation):
    run = os.environ.get("SMOKE_RUN", "")
    engine = get_engine()
    url = engine.url if engine else None
    if (get_settings().app_env != "production" or not re.fullmatch(r"agentxsmoke[0-9a-f]{32}", run)
            or not url or (url.host, url.port, url.database, url.username) != ("smoke-db", 5432, "smoke", "smoke")
            or url.query):
        raise RuntimeError("Unexpected smoke configuration")
    with engine.begin() as conn:
        identity = conn.execute(text("SELECT current_database(), current_user, current_setting('cluster_name'), "
                                     "(SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid())")).one()
        if tuple(identity) != ("smoke", "smoke", run, True):
            raise RuntimeError("Unexpected smoke database identity or transport")
        if operation == "init":
            conn.execute(text("CREATE SCHEMA extensions"))
            conn.execute(text("CREATE EXTENSION vector WITH SCHEMA extensions"))
            conn.execute(text("CREATE SCHEMA agentx_checkpoints"))
    if operation == "init":
        command.upgrade(Config("alembic.ini"), "head")
        with checkpoint_saver() as saver:
            saver.setup()
        return
    if operation == "status":
        from alembic.script import ScriptDirectory
        head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
        with engine.connect() as conn:
            revision = conn.scalar(text("SELECT version_num FROM alembic_version"))
            vector = conn.scalar(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
            conn.execute(text("SELECT '[1,2,3]'::extensions.vector"))
        if revision != head or not vector:
            raise RuntimeError("Migration or vector compatibility failure")
        print(json.dumps({"revision":revision,"pgvector":vector,"tls":True,"identity_verified":True}))
        return
    if operation not in {"seed", "seed-after-restart", "verify", "verify-after-restart"}:
        raise ValueError("Unknown probe")
    objective = "Qualify synthetic lead " + ("B" if operation.endswith("-after-restart") else "A")
    with Session(engine) as db:
        if operation.startswith("seed"):
            owner = db.query(User).filter_by(email="operator@example.test").one_or_none()
            if owner is None:
                owner = User(name="Smoke operator", email="operator@example.test")
                db.add(owner)
                db.commit()
            workflow = create_workflow(db, owner.id, objective, f"Smoke Company {objective[-1]}")
            decide(db, workflow.approval_id, True, owner.id)
        else:
            deadline = monotonic() + 60
            while monotonic() < deadline:
                workflow = db.query(SandboxWorkflow).filter_by(objective=objective).one()
                if workflow.status == "completed" and verified_completed_result(
                        db, workflow, db.get(Approval, workflow.approval_id), db.get(Task, workflow.task_id)):
                    print(json.dumps({"workflow_status":"completed","outcome_verified":True,"after_restart":operation.endswith("-after-restart")}))
                    return
                db.rollback()
                sleep(1)
            raise RuntimeError("Timed out waiting for verified business outcome")


if __name__ == "__main__":
    main(sys.argv[1])
