"""Explicit isolated-only checkpoint cleanup. Defaults to a dry run."""
import argparse
from uuid import UUID
from app.core.config import get_settings
from app.core.database import get_engine
from app.services.checkpoint_cleanup_service import clean_isolated_orphans


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--thread-id',type=UUID,action='append',default=None)
    args=parser.parse_args()
    if get_settings().app_env != 'test':
        raise SystemExit('Checkpoint cleanup requires the isolated test environment')
    if args.apply and not args.thread_id:
        parser.error('Apply requires explicit --thread-id selections from a reviewed dry run.')
    result=clean_isolated_orphans(get_engine(),apply=args.apply,thread_ids=args.thread_id)
    print(f"Eligible threads: {result['eligible_threads']}; deleted threads: {result['deleted_threads']}")


if __name__ == '__main__':
    main()
