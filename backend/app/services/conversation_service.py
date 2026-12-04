from uuid import UUID

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import Agent, Conversation, Message, User
from app.services.agent_service import by_type, ensure_default_agents


class ConversationReferenceNotFound(LookupError):
    """A supplied foreign-key resource was not found."""


def create(db: Session, title: str, user_id: UUID | None = None, agent_id: UUID | None = None):
    if user_id is not None and db.get(User, user_id) is None:
        raise ConversationReferenceNotFound("User not found")

    if agent_id is not None:
        if db.get(Agent, agent_id) is None:
            raise ConversationReferenceNotFound("Agent not found")
    else:
        # Conversations created from the general endpoint belong to the actual,
        # persisted Supervisor Agent, never to a fabricated UUID.
        ensure_default_agents(db)
        supervisor = by_type(db, "supervisor")
        if supervisor is None:
            raise RuntimeError("Supervisor Agent could not be initialized.")
        agent_id = supervisor.id

    item = Conversation(title=title, user_id=user_id, agent_id=agent_id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item
def message(db: Session, conversation_id, role: str, content: str, metadata=None):
    item=Message(conversation_id=conversation_id,role=role,content=content,metadata_=metadata or {}); db.add(item); db.commit(); return item


def generation_history(db: Session, conversation_id: UUID, owner: UUID) -> list[dict[str, str]]:
    """Return recent ordinary chat turns explicitly marked for model context."""
    rows = (db.query(Message.role, func.substr(Message.content, 1, 1000))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .filter(Conversation.id == conversation_id, Conversation.user_id == owner,
                    Message.role.in_(("user", "assistant")),
                    Message.metadata_["ordinary_chat"].as_boolean().is_(True))
            .order_by(Message.created_at.desc(), Message.id.desc()).limit(8).all())
    return [{"role": role, "text": content} for role, content in reversed(rows)]
