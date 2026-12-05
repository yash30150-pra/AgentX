from abc import ABC, abstractmethod
import logging
from time import perf_counter
from typing import Any
from sqlalchemy.orm import Session
from app.models import ToolExecution

logger = logging.getLogger(__name__)
class Tool(ABC):
    name: str; description: str; requires_approval=False
    @abstractmethod
    def run(self, payload: dict[str,Any]) -> dict[str,Any]: ...
    def execute(self, db: Session, agent_id, task_id, payload):
        record=ToolExecution(agent_id=agent_id,task_id=task_id,tool_name=self.name,input_data=payload,status="running"); db.add(record); db.commit(); started=perf_counter()
        try: output=self.run(payload); record.status="success"
        except Exception as exc:
            db.rollback()
            # Preserve safe diagnostics without placing provider responses or
            # credentials from an exception message into an API-visible record.
            logger.error("Tool '%s' failed for task %s (%s)", self.name, task_id, type(exc).__name__)
            record.status="failed"; record.error_message=f"Tool failed with {type(exc).__name__}."; output={"status":"error","message":"Tool execution failed.","error_type":type(exc).__name__}
            from app.services.knowledge_answer_service import KnowledgeAnswerError
            if isinstance(exc,KnowledgeAnswerError):
                output["diagnostics"]={"stage":exc.stage,"reason":exc.code}
        record.output_data=output; record.execution_time=int((perf_counter()-started)*1000); db.commit(); return output
