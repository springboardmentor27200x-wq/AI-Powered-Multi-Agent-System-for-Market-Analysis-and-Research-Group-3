"""Track graph-level recovery attempts for durable research tasks."""

import sqlalchemy as sa
from alembic import op

revision = "c4d5e6f7a8b9"
down_revision = "b315cef021a2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "research_tasks",
        sa.Column("recovery_attempts", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade():
    op.drop_column("research_tasks", "recovery_attempts")
