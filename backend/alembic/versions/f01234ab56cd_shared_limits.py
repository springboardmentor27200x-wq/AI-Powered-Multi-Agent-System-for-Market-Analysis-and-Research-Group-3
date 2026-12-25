"""Share request budgets across API processes and index the report queue."""

import sqlalchemy as sa
from alembic import op

revision = "f01234ab56cd"
down_revision = "ebf114a82d33"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rate_limit_windows",
        sa.Column("key", sa.String(64), primary_key=True),
        sa.Column("requests", sa.Integer, nullable=False),
        sa.Column("expires_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_rate_limit_windows_expires_at", "rate_limit_windows", ["expires_at"])
    op.create_index(
        "ix_research_tasks_mode_status_id", "research_tasks", ["provider_mode", "status", "id"]
    )


def downgrade():
    op.drop_index("ix_research_tasks_mode_status_id", table_name="research_tasks")
    op.drop_table("rate_limit_windows")
