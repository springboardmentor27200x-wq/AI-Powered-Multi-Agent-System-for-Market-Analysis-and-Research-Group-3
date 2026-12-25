"""Wave C: Add reporting_period on financial_documents, DataSource failure/latest telemetry, and workspace_selection_events

Revision ID: 0005_wave_c_reliability
Revises: 0004_wave_a_freshness_dedup
Create Date: 2026-12-07 20:50:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0005_wave_c_reliability"
down_revision: Union[str, Sequence[str], None] = "0004_wave_a_freshness_dedup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "financial_documents",
        sa.Column("reporting_period", sa.String(64), nullable=True),
    )

    op.add_column(
        "data_sources",
        sa.Column("last_failed_retrieval", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column("latest_ingestion_records", sa.Integer(), nullable=True),
    )
    op.add_column(
        "data_sources",
        sa.Column(
            "last_stock_id",
            sa.Integer(),
            sa.ForeignKey("stocks.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "data_sources",
        sa.Column("last_stock_record_count", sa.Integer(), nullable=True),
    )

    op.create_table(
        "workspace_selection_events",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "stock_id",
            sa.Integer(),
            sa.ForeignKey("stocks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_surface", sa.String(32), nullable=False, server_default="WORKSPACE_SWITCH"),
        sa.Column("action_id", sa.String(64), nullable=True),
        sa.Column(
            "selected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_workspace_selection_events_user_id", "workspace_selection_events", ["user_id"])
    op.create_index("ix_workspace_selection_events_stock_id", "workspace_selection_events", ["stock_id"])
    op.create_index("ix_workspace_selection_events_action_id", "workspace_selection_events", ["action_id"])
    op.create_index("ix_workspace_selection_events_selected_at", "workspace_selection_events", ["selected_at"])


def downgrade() -> None:
    op.drop_index("ix_workspace_selection_events_selected_at", table_name="workspace_selection_events")
    op.drop_index("ix_workspace_selection_events_action_id", table_name="workspace_selection_events")
    op.drop_index("ix_workspace_selection_events_stock_id", table_name="workspace_selection_events")
    op.drop_index("ix_workspace_selection_events_user_id", table_name="workspace_selection_events")
    op.drop_table("workspace_selection_events")

    op.drop_column("data_sources", "last_stock_record_count")
    op.drop_column("data_sources", "last_stock_id")
    op.drop_column("data_sources", "latest_ingestion_records")
    op.drop_column("data_sources", "last_failed_retrieval")

    op.drop_column("financial_documents", "reporting_period")
