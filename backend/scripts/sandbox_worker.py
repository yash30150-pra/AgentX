"""Run as a separate, explicitly enabled process; not a FastAPI background task."""
import argparse
import time
import logging
from contextlib import nullcontext
from uuid import UUID
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.services.sandbox_job_service import run_one
from app.services.worker_health_service import advertise_worker


def main():
    parser=argparse.ArgumentParser(); parser.add_argument("--once",action="store_true"); parser.add_argument("--workflow-id",type=UUID); args=parser.parse_args()
    if args.workflow_id is not None and not args.once: parser.error("--workflow-id requires --once")
    if not get_settings().sandbox_workflows_enabled:
        raise SystemExit("Sandbox workflows are disabled.")
    factory=get_session_factory()
    if factory is None: raise SystemExit("Database is not configured.")
    try:
        with nullcontext() if args.once else advertise_worker(factory.kw['bind']):
            failures=0
            while True:
                try:
                    worked=run_one(factory,workflow_id=args.workflow_id);failures=0
                except Exception as exc:
                    logging.getLogger(__name__).error('sandbox_worker_iteration_failed type=%s',type(exc).__name__)
                    if args.once:raise SystemExit('Scoped worker execution failed; inspect sanitized job diagnostics.') from None
                    failures+=1;time.sleep(min(30,2*failures));continue
                if args.once: break
                if not worked: time.sleep(2)
    except SystemExit:raise
    except Exception as exc:
        logging.getLogger(__name__).error('sandbox_worker_unavailable type=%s',type(exc).__name__)
        raise SystemExit('Worker database session is unavailable.') from None


if __name__ == "__main__": main()
