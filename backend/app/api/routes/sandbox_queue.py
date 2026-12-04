"""Owner-scoped queue counts; these do not indicate worker health."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.api.routes.sandbox_workflows import enabled
from app.core.authentication import get_current_user
from app.core.database import get_db_session
from app.models import SandboxExecutionJob

router=APIRouter(prefix="/sandbox/queue",tags=["sandbox queue"],dependencies=[Depends(enabled)])


class QueueSummary(BaseModel):
    pending: int
    processing: int
    completed: int
    failed: int
    cancelled: int
    worker_status: str = "unknown"


@router.get("",response_model=QueueSummary)
def summary(db: Session = Depends(get_db_session),user=Depends(get_current_user)):
    rows=(db.query(SandboxExecutionJob.status,func.count(SandboxExecutionJob.id))
          .filter_by(user_id=user.id).group_by(SandboxExecutionJob.status).all())
    counts={"pending":0,"processing":0,"completed":0,"failed":0,"cancelled":0}
    for status,count in rows:
        if status in counts: counts[status]=count
    return QueueSummary(**counts)
