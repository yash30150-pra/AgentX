"""Phase 2 autonomous agent persistence foundation.

Revision ID: 20261109_01
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261109_01"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("users", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("name", sa.String(200), nullable=False), sa.Column("email", sa.String(320), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_table("agents", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("name", sa.String(120), nullable=False), sa.Column("agent_type", sa.String(50), nullable=False), sa.Column("description", sa.Text(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("configuration", postgresql.JSONB(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False), sa.UniqueConstraint("name"))
    op.create_index("ix_agents_agent_type", "agents", ["agent_type"]); op.create_index("ix_agents_status", "agents", ["status"])
    op.create_table("conversations", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL")), sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL")), sa.Column("title", sa.String(250), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_conversations_user_id", "conversations", ["user_id"]); op.create_index("ix_conversations_agent_id", "conversations", ["agent_id"]); op.create_index("ix_conversations_status", "conversations", ["status"])
    op.create_table("messages", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False), sa.Column("role", sa.String(32), nullable=False), sa.Column("content", sa.Text(), nullable=False), sa.Column("metadata", postgresql.JSONB(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_messages_conversation_id", "messages", ["conversation_id"]); op.create_index("ix_messages_role", "messages", ["role"])
    op.create_table("tasks", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL")), sa.Column("conversation_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("conversations.id", ondelete="SET NULL")), sa.Column("title", sa.String(250), nullable=False), sa.Column("description", sa.Text(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("priority", sa.String(32), nullable=False), sa.Column("result", postgresql.JSONB()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_tasks_agent_id", "tasks", ["agent_id"]); op.create_index("ix_tasks_conversation_id", "tasks", ["conversation_id"]); op.create_index("ix_tasks_status", "tasks", ["status"]); op.create_index("ix_tasks_priority", "tasks", ["priority"]); op.create_index("ix_tasks_agent_status", "tasks", ["agent_id", "status"])
    op.create_table("approvals", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False), sa.Column("action_type", sa.String(80), nullable=False), sa.Column("action_payload", postgresql.JSONB(), nullable=False), sa.Column("status", sa.String(32), nullable=False), sa.Column("approved_by", sa.String(200)), sa.Column("rejection_reason", sa.Text()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False), sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_approvals_task_id", "approvals", ["task_id"]); op.create_index("ix_approvals_action_type", "approvals", ["action_type"]); op.create_index("ix_approvals_status", "approvals", ["status"]); op.create_index("ix_approvals_status_created", "approvals", ["status", "created_at"])
    op.create_table("tool_executions", sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True), sa.Column("agent_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("agents.id", ondelete="SET NULL")), sa.Column("task_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tasks.id", ondelete="SET NULL")), sa.Column("tool_name", sa.String(100), nullable=False), sa.Column("input_data", postgresql.JSONB(), nullable=False), sa.Column("output_data", postgresql.JSONB()), sa.Column("status", sa.String(32), nullable=False), sa.Column("error_message", sa.Text()), sa.Column("execution_time", sa.Integer()), sa.Column("created_at", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_tool_executions_agent_id", "tool_executions", ["agent_id"]); op.create_index("ix_tool_executions_task_id", "tool_executions", ["task_id"]); op.create_index("ix_tool_executions_tool_name", "tool_executions", ["tool_name"]); op.create_index("ix_tool_executions_status", "tool_executions", ["status"]); op.create_index("ix_tool_executions_task_created", "tool_executions", ["task_id", "created_at"])


def downgrade() -> None:
    raise RuntimeError("Phase 2 migration is intentionally non-destructive; tables are not dropped automatically.")
