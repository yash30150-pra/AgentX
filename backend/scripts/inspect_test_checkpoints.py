"""Read-only orphan candidates in the guarded disposable local database.

This report deliberately does not delete checkpoints: candidate status is a
snapshot, not a safe deletion authorization or proof that creation is idle.
"""
import argparse
from datetime import datetime, timedelta, timezone
from uuid import UUID
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import get_engine


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--min-age-hours",type=int,default=24)
    args=parser.parse_args()
    if args.min_age_hours < 1: parser.error("Minimum age must be at least one hour")
    if get_settings().app_env != "test": raise SystemExit("This inspection is limited to the isolated test database.")
    engine=get_engine(); url=engine.url
    if (url.host,url.port,url.database,url.username)!=("127.0.0.1",5433,"agentx_test","agentx_test"):
        raise SystemExit("Unexpected database target")
    cutoff=datetime.now(timezone.utc)-timedelta(hours=args.min_age_hours)
    with engine.connect() as conn:
        if tuple(conn.execute(text("select current_database(),current_user")).one()) != ("agentx_test","agentx_test"):
            raise SystemExit("Unexpected connected database")
        rows=conn.execute(text("""
            SELECT c.thread_id, array_agg(c.checkpoint->>'ts') AS times
            FROM agentx_checkpoints.checkpoints c
            WHERE NOT EXISTS (SELECT 1 FROM public.sandbox_workflows w WHERE w.id::text=c.thread_id)
            GROUP BY c.thread_id ORDER BY c.thread_id LIMIT 1001
        """)).all()
    candidates=0; skipped=0
    for thread_id,times in rows[:1000]:
        try:
            UUID(thread_id)
            parsed=[datetime.fromisoformat(value.replace("Z","+00:00")) for value in times]
            if not parsed or any(item.tzinfo is None for item in parsed): raise ValueError
            if max(parsed)<cutoff: candidates+=1
        except (TypeError, ValueError, AttributeError):
            skipped+=1
    print(f"Read-only checkpoint inspection: {candidates} aged orphan candidates; {skipped} skipped; more results: {len(rows)>1000}. No checkpoints deleted.")


if __name__ == "__main__": main()
