"""Read-only readiness checks; never initializes checkpoints or calls a provider."""
import logging
from sqlalchemy import text
from langgraph.checkpoint.postgres import PostgresSaver
from app.core.config import get_settings
from app.core.database import get_engine
from app.services.worker_health_service import observed_worker_status

logger=logging.getLogger(__name__)


def readiness():
    report={'database':'unavailable','checkpoints':'not_required','worker_connection':'not_required','providers':'not_probed'}
    try:
        settings=get_settings();engine=get_engine()
        if engine is None:return {'status':'not_ready',**report}
        with engine.connect() as conn:
            if conn.scalar(text('SELECT 1'))!=1:return {'status':'not_ready',**report}
            report['database']='connected'
            if settings.sandbox_workflows_enabled:
                present=conn.scalar(text("""SELECT bool_and(to_regclass(name) IS NOT NULL) FROM unnest(ARRAY[
                    'agentx_checkpoints.checkpoint_migrations','agentx_checkpoints.checkpoints',
                    'agentx_checkpoints.checkpoint_blobs','agentx_checkpoints.checkpoint_writes']) AS required(name)"""))
                if present:
                    version=conn.scalar(text('SELECT max(v) FROM agentx_checkpoints.checkpoint_migrations'))
                    report['checkpoints']='compatible' if version==len(PostgresSaver.MIGRATIONS)-1 else 'incompatible'
                else:report['checkpoints']='missing'
        if settings.sandbox_workflows_enabled:report['worker_connection']=observed_worker_status(engine)
        ready=report['database']=='connected' and report['checkpoints'] in {'compatible','not_required'}
        if settings.sandbox_workflows_enabled:ready=ready and report['worker_connection']=='connection_observed'
        return {'status':'ready' if ready else 'not_ready',**report}
    except Exception as exc:
        logger.warning('readiness_probe_failed type=%s',type(exc).__name__)
        return {'status':'not_ready',**report}
