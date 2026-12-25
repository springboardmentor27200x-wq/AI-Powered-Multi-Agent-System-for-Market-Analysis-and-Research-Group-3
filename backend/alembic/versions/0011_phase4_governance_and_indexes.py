"""Add Phase 4 validation telemetry, non-PII provider usage logs, and analytics query indexes

Revision ID: 0011_phase4_governance
Revises: 0010_market_instrument_types
Create Date: 2026-12-23 12:30:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0011_phase4_governance"
down_revision: Union[str, Sequence[str], None] = "0010_market_instrument_types"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "workflow_executions",
        sa.Column(
            "validation_telemetry",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
    )

    op.create_table(
        "provider_usage_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("provider_name", sa.String(length=32), nullable=False),
        sa.Column("operation", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("model_name", sa.String(length=64), nullable=True),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("retry_after_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_provider_usage_logs_id", "provider_usage_logs", ["id"], unique=False)
    op.create_index("ix_provider_usage_logs_provider_name", "provider_usage_logs", ["provider_name"], unique=False)
    op.create_index("ix_provider_usage_logs_status", "provider_usage_logs", ["status"], unique=False)
    op.create_index("ix_provider_usage_logs_created_at", "provider_usage_logs", ["created_at"], unique=False)
    op.create_index(
        "ix_provider_usage_provider_created",
        "provider_usage_logs",
        ["provider_name", "created_at"],
        unique=False,
    )

    op.create_index("ix_user_sessions_expires_revoked", "user_sessions", ["expires_at", "revoked_at"], unique=False)
    op.create_index("ix_search_history_searched_at", "search_history", ["searched_at"], unique=False)
    op.create_index("ix_agent_results_created_agent", "agent_results", ["created_at", "agent_name"], unique=False)
    op.create_index("ix_workflow_exec_created_status", "workflow_executions", ["created_at", "execution_status"], unique=False)
    op.create_index("ix_assistant_msg_created_role", "assistant_messages", ["created_at", "role", "resolved_intent"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_assistant_msg_created_role", table_name="assistant_messages")
    op.drop_index("ix_workflow_exec_created_status", table_name="workflow_executions")
    op.drop_index("ix_agent_results_created_agent", table_name="agent_results")
    op.drop_index("ix_search_history_searched_at", table_name="search_history")
    op.drop_index("ix_user_sessions_expires_revoked", table_name="user_sessions")

    op.drop_index("ix_provider_usage_provider_created", table_name="provider_usage_logs")
    op.drop_index("ix_provider_usage_logs_created_at", table_name="provider_usage_logs")
    op.drop_index("ix_provider_usage_logs_status", table_name="provider_usage_logs")
    op.drop_index("ix_provider_usage_logs_provider_name", table_name="provider_usage_logs")
    op.drop_index("ix_provider_usage_logs_id", table_name="provider_usage_logs")
    op.drop_table("provider_usage_logs")

    op.drop_column("workflow_executions", "validation_telemetry")
