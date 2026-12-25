"""Milestone 3: Add workflow_executions table for LangGraph comprehensive research orchestration

Revision ID: 0006_milestone3_langgraph_workflows
Revises: 0005_wave_c_reliability
Create Date: 2026-12-08 13:00:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0006_m3_langgraph_workflows"
down_revision: Union[str, Sequence[str], None] = "0005_wave_c_reliability"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workflow_executions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workflow_id", sa.String(64), nullable=False),
        sa.Column(
            "research_task_id",
            sa.Integer(),
            sa.ForeignKey("research_tasks.id", ondelete="CASCADE"),
            nullable=True,
        ),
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
        sa.Column("idempotency_key", sa.String(128), nullable=True),
        sa.Column("worker_instance_id", sa.String(64), nullable=True),
        sa.Column("analysis_period", sa.String(32), nullable=False, server_default="1y"),
        sa.Column("force_refresh", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("workflow_input_snapshot_id", sa.String(128), nullable=True),
        sa.Column("snapshot_capture_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_input_fingerprints", sa.JSON(), nullable=True),
        sa.Column("linked_result_ids", sa.JSON(), nullable=True),
        sa.Column("execution_status", sa.String(32), nullable=False, server_default="PENDING"),
        sa.Column("node_statuses", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("agent_execution_statuses", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("errors", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("warnings", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("data_coverage_limitations", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("detected_conflicts", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("consolidated_report", sa.JSON(), nullable=True),
        sa.Column("methodology_versions", sa.JSON(), nullable=True),
        sa.Column("report_schema_version", sa.String(32), nullable=False, server_default="1.0"),
        sa.Column("ai_available", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("model_name", sa.String(64), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("user_id", "idempotency_key", name="uq_workflow_exec_user_idempotency"),
    )
    op.create_index("ix_workflow_executions_workflow_id", "workflow_executions", ["workflow_id"], unique=True)
    op.create_index("ix_workflow_executions_research_task_id", "workflow_executions", ["research_task_id"])
    op.create_index("ix_workflow_executions_user_id", "workflow_executions", ["user_id"])
    op.create_index("ix_workflow_executions_stock_id", "workflow_executions", ["stock_id"])
    op.create_index("ix_workflow_executions_idempotency_key", "workflow_executions", ["idempotency_key"])
    op.create_index("ix_workflow_executions_worker_instance_id", "workflow_executions", ["worker_instance_id"])
    op.create_index("ix_workflow_executions_snapshot_id", "workflow_executions", ["workflow_input_snapshot_id"])
    op.create_index("ix_workflow_executions_execution_status", "workflow_executions", ["execution_status"])
    op.create_index("ix_workflow_executions_created_at", "workflow_executions", ["created_at"])
    op.create_index("ix_workflow_exec_user_stock_created", "workflow_executions", ["user_id", "stock_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_workflow_exec_user_stock_created", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_created_at", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_execution_status", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_snapshot_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_worker_instance_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_idempotency_key", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_stock_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_user_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_research_task_id", table_name="workflow_executions")
    op.drop_index("ix_workflow_executions_workflow_id", table_name="workflow_executions")
    op.drop_table("workflow_executions")
