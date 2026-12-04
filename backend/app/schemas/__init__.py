from datetime import datetime
from typing import Any
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.documents import DocumentProcessingResponse, DocumentResponse, DocumentUploadResponse


class AITestRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=20_000, examples=["Introduce yourself as AgentX"])


class AITestResponse(BaseModel):
    status: str
    model: str
    response: str

class ORMModel(BaseModel): model_config = ConfigDict(from_attributes=True)
class Page(BaseModel): limit: int = Field(20, ge=1, le=100); offset: int = Field(0, ge=0)
class AgentOut(ORMModel): id: UUID; name: str; agent_type: str; description: str; status: str; configuration: dict[str, Any]; created_at: datetime
class ConversationCreate(BaseModel): title: str = Field(min_length=1, max_length=250); user_id: UUID | None = None
class ConversationOut(ORMModel): id: UUID; title: str; status: str; agent_id: UUID | None; user_id: UUID | None; created_at: datetime
class MessageOut(ORMModel): id: UUID; role: str; content: str; created_at: datetime; metadata_: dict[str, Any] = Field(default_factory=dict, serialization_alias="metadata")
class ChatRequest(BaseModel): conversation_id: UUID | None = None; message: str = Field(min_length=1, max_length=10000); user_id: UUID | None = None; use_knowledge: bool = False; plan_with_gemini: bool = False
class ChatStep(BaseModel):
    step_id: str
    agent: str
    tool: str | None
    status: str

class ChatResponse(BaseModel): conversation_id: UUID; task_id: UUID; handled_by: str; status: str; response: str; approval_id: UUID | None = None; sources: list[dict[str, Any]] = Field(default_factory=list); knowledge_status: str | None = None; steps: list[ChatStep] = Field(default_factory=list)
class ApprovalDecision(BaseModel): approved_by: str | None = Field(default=None, min_length=1, max_length=200); rejection_reason: str | None = Field(None, max_length=2000)
class ApprovalOut(ORMModel): id: UUID; task_id: UUID; action_type: str; action_payload: dict[str, Any]; status: str; approved_by: str | None; rejection_reason: str | None; created_at: datetime
class TaskOut(ORMModel): id: UUID; title: str; status: str; priority: str; agent_id: UUID | None; conversation_id: UUID | None; result: dict[str, Any] | None; created_at: datetime
class ActivityOut(ORMModel): id: UUID; tool_name: str; status: str; error_message: str | None; execution_time: int | None; task_id: UUID | None; created_at: datetime
