"""Milestone 3 Final Grounding: Upgrade workflow JSON payloads to JSONB and add report persistence telemetry

Revision ID: 0007_m3_report_grounding
Revises: 0006_m3_langgraph_workflows
Create Date: 2026-12-09 19:15:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_m3_report_grounding"
down_revision: Union[str, Sequence[str], None] = "0006_m3_langgraph_workflows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for col in (
            "agent_input_fingerprints",
            "linked_result_ids",
            "node_statuses",
            "agent_execution_statuses",
            "errors",
            "warnings",
            "data_coverage_limitations",
            "detected_conflicts",
            "consolidated_report",
            "methodology_versions",
        ):
            op.execute(f"ALTER TABLE workflow_executions ALTER COLUMN {col} DROP DEFAULT")
            op.execute(
                f"ALTER TABLE workflow_executions ALTER COLUMN {col} TYPE JSONB USING {col}::jsonb"
            )
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN node_statuses SET DEFAULT '{}'::jsonb")
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN agent_execution_statuses SET DEFAULT '{}'::jsonb")
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN errors SET DEFAULT '[]'::jsonb")
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN warnings SET DEFAULT '[]'::jsonb")
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN data_coverage_limitations SET DEFAULT '{}'::jsonb")
        op.execute("ALTER TABLE workflow_executions ALTER COLUMN detected_conflicts SET DEFAULT '[]'::jsonb")

    op.add_column(
        "workflow_executions",
        sa.Column("is_report_persisted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "workflow_executions",
        sa.Column("execution_duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column(
        "workflow_executions",
        sa.Column("report_generated_at", sa.DateTime(timezone=True), nullable=True),
    )

    # Preserve existing rows cleanly while backfilling persistence/duration/timestamp telemetry
    op.execute(
        """
        UPDATE workflow_executions
        SET is_report_persisted = (consolidated_report IS NOT NULL),
            execution_duration_ms = CASE
                WHEN completed_at IS NOT NULL AND started_at IS NOT NULL
                THEN GREATEST(0, CAST(EXTRACT(EPOCH FROM (completed_at - started_at)) * 1000 AS INTEGER))
                ELSE NULL
            END,
            report_generated_at = CASE
                WHEN consolidated_report IS NOT NULL THEN COALESCE(completed_at, updated_at)
                ELSE NULL
            END
        """
    )


def downgrade() -> None:
    op.drop_column("workflow_executions", "report_generated_at")
    op.drop_column("workflow_executions", "execution_duration_ms")
    op.drop_column("workflow_executions", "is_report_persisted")
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for col in (
            "agent_input_fingerprints",
            "linked_result_ids",
            "node_statuses",
            "agent_execution_statuses",
            "errors",
            "warnings",
            "data_coverage_limitations",
            "detected_conflicts",
            "consolidated_report",
            "methodology_versions",
        ):
            op.execute(f"ALTER TABLE workflow_executions ALTER COLUMN {col} DROP DEFAULT")
            op.execute(
                f"ALTER TABLE workflow_executions ALTER COLUMN {col} TYPE JSON USING {col}::json"
            )
