"""Run as a separate, explicitly enabled process; not a FastAPI background task."""
import argparse
import time
from uuid import UUID
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.services.sandbox_job_service import run_one


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--once",action="store_true"); parser.add_argument("--workflow-id",type=UUID); args=parser.parse_args()
    if args.workflow_id is not None and not args.once: parser.error("--workflow-id requires --once")
    if not get_settings().sandbox_workflows_enabled:
        raise SystemExit("Sandbox workflows are disabled.")
    factory=get_session_factory()
    if factory is None: raise SystemExit("Database is not configured.")
    while True:
        worked=run_one(factory,workflow_id=args.workflow_id)
        if args.once: break
        if not worked: time.sleep(2)


if __name__ == "__main__": main()
