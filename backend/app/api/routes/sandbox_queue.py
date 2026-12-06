"""Owner-scoped queue counts; these do not indicate worker health."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.api.routes.sandbox_workflows import enabled
from app.core.authentication import get_current_user
from app.core.database import get_db_session
from app.models import SandboxExecutionJob
from app.services.worker_health_service import observed_worker_status

router=APIRouter(prefix="/sandbox/queue",tags=["sandbox queue"],dependencies=[Depends(enabled)])


class QueueSummary(BaseModel):
    pending: int
    processing: int
    completed: int
    failed: int
    cancelled: int
    worker_status: str = "unknown"
    expired_leases: int = 0
    retry_waiting: int = 0
    observation_notice: str = 'Database connection presence is not proof of responsiveness or guaranteed execution.'


@router.get("",response_model=QueueSummary)
def summary(db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    rows=(db.query(SandboxExecutionJob.status,func.count(SandboxExecutionJob.id))
          .filter_by(user_id=user.id).group_by(SandboxExecutionJob.status).all())
    counts={"pending":0,"processing":0,"completed":0,"failed":0,"cancelled":0}
    for status,count in rows:
        if status in counts: counts[status]=count
    now=func.clock_timestamp()
    expired=db.query(func.count(SandboxExecutionJob.id)).filter_by(user_id=user.id,status='processing').filter(SandboxExecutionJob.lease_expires_at<=now).scalar()
    waiting=db.query(func.count(SandboxExecutionJob.id)).filter_by(user_id=user.id,status='pending').filter(SandboxExecutionJob.next_attempt_at>now).scalar()
    return QueueSummary(**counts,expired_leases=expired,retry_waiting=waiting,worker_status=observed_worker_status(db.get_bind()))
