"""Add user-scoped assistant_conversations and assistant_messages tables for EquityLens Copilot

Revision ID: 0009_assistant_copilot
Revises: 0008_user_watchlist
Create Date: 2026-12-21 23:10:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0009_assistant_copilot"
down_revision: Union[str, Sequence[str], None] = "0008_user_watchlist"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    jsonb_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "assistant_conversations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("conversation_uid", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("stock_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("last_intent", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["stock_id"], ["stocks.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("conversation_uid"),
    )
    op.create_index("ix_assistant_conversations_id", "assistant_conversations", ["id"], unique=False)
    op.create_index("ix_assistant_conversations_conversation_uid", "assistant_conversations", ["conversation_uid"], unique=True)
    op.create_index("ix_assistant_conversations_user_id", "assistant_conversations", ["user_id"], unique=False)
    op.create_index("ix_assistant_conversations_stock_id", "assistant_conversations", ["stock_id"], unique=False)
    op.create_index("ix_assistant_conversations_updated_at", "assistant_conversations", ["updated_at"], unique=False)
    op.create_index("ix_assistant_conv_user_updated", "assistant_conversations", ["user_id", "updated_at"], unique=False)

    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("request_idempotency_key", sa.String(length=128), nullable=True),
        sa.Column("resolved_intent", sa.String(length=64), nullable=True),
        sa.Column("context_snapshot", jsonb_type, nullable=True),
        sa.Column("evidence_references", jsonb_type, nullable=True),
        sa.Column("execution_metadata", jsonb_type, nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["assistant_conversations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "conversation_id",
            "user_id",
            "role",
            "request_idempotency_key",
            name="uq_assistant_msg_idempotency",
        ),
    )
    op.create_index("ix_assistant_messages_id", "assistant_messages", ["id"], unique=False)
    op.create_index("ix_assistant_messages_conversation_id", "assistant_messages", ["conversation_id"], unique=False)
    op.create_index("ix_assistant_messages_user_id", "assistant_messages", ["user_id"], unique=False)
    op.create_index("ix_assistant_messages_request_idempotency_key", "assistant_messages", ["request_idempotency_key"], unique=False)
    op.create_index("ix_assistant_messages_created_at", "assistant_messages", ["created_at"], unique=False)
    op.create_index("ix_assistant_msg_conv_created", "assistant_messages", ["conversation_id", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_assistant_msg_conv_created", table_name="assistant_messages")
    op.drop_index("ix_assistant_messages_created_at", table_name="assistant_messages")
    op.drop_index("ix_assistant_messages_request_idempotency_key", table_name="assistant_messages")
    op.drop_index("ix_assistant_messages_user_id", table_name="assistant_messages")
    op.drop_index("ix_assistant_messages_conversation_id", table_name="assistant_messages")
    op.drop_index("ix_assistant_messages_id", table_name="assistant_messages")
    op.drop_table("assistant_messages")

    op.drop_index("ix_assistant_conv_user_updated", table_name="assistant_conversations")
    op.drop_index("ix_assistant_conversations_updated_at", table_name="assistant_conversations")
    op.drop_index("ix_assistant_conversations_stock_id", table_name="assistant_conversations")
    op.drop_index("ix_assistant_conversations_user_id", table_name="assistant_conversations")
    op.drop_index("ix_assistant_conversations_conversation_uid", table_name="assistant_conversations")
    op.drop_index("ix_assistant_conversations_id", table_name="assistant_conversations")
    op.drop_table("assistant_conversations")
