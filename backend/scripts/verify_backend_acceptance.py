"""Run the backend suite only on the approved isolated DB; save sanitized counts/IDs."""
import io
import json
import os
import sys
import unittest
from pathlib import Path
from sqlalchemy import text
from app.core.config import get_settings
from app.core.database import get_engine


def flatten(suite):
    for test in suite:
        if isinstance(test,unittest.TestSuite):yield from flatten(test)
        else:yield test


def main():
    settings=get_settings();engine=get_engine()
    if settings.app_env!='test' or os.environ.get('AGENTX_ISOLATED_POSTGRES_TESTS')!='1' or engine is None:
        raise SystemExit('Explicit isolated test configuration is required.')
    url=engine.url
    if (url.host,url.port,url.database,url.username)!=('127.0.0.1',5433,'agentx_test','agentx_test'):
        raise SystemExit('Unexpected database target.')
    with engine.connect() as conn:
        if tuple(conn.execute(text('select current_database(),current_user')).one())!=('agentx_test','agentx_test'):
            raise SystemExit('Unexpected connected database identity.')
    suite=unittest.defaultTestLoader.discover('tests')
    ids=[test.id() for test in flatten(suite)]
    print('Backend acceptance started; discovered tests:',len(ids),flush=True)
    result=unittest.TextTestRunner(stream=io.StringIO(),verbosity=0).run(suite)
    skipped={test.id() for test,_ in result.skipped}
    failures=[test.id().split(' (')[0] for test,_ in result.failures]
    errors=[test.id().split(' (')[0] for test,_ in result.errors]
    report={'scope':'Full backend regression on guarded isolated PostgreSQL; synthetic fixtures, mocked external providers; no continuous worker.',
        'tests_run':result.testsRun,'distinct_test_count':len(set(ids)-skipped),'skipped':len(result.skipped),
        'failures':failures,'errors':errors,'successful':result.wasSuccessful(),'test_ids':sorted(set(ids)-skipped)}
    path=Path(__file__).resolve().parents[2]/'deliverables'/'BACKEND_OPERATIONAL_TESTS.json'
    path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='test_ids'}),flush=True)
    engine.dispose()
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__=='__main__':main()
