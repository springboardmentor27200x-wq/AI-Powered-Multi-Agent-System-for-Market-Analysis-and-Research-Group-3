"""Persist the requested provider mode and node retry budgets."""

import sqlalchemy as sa
from alembic import op

revision = "b315cef021a2"
down_revision = "a221d74cb981"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("source_documents") as batch:
        batch.alter_column("source_url", existing_type=sa.String(1000), type_=sa.Text())
    op.add_column("research_tasks", sa.Column("provider_mode", sa.String(16)))
    op.add_column("agent_results", sa.Column("attempts", sa.Integer(), nullable=False,
                                            server_default="0"))


def downgrade():
    with op.batch_alter_table("source_documents") as batch:
        batch.alter_column("source_url", existing_type=sa.Text(), type_=sa.String(1000))
    op.drop_column("agent_results", "attempts")
    op.drop_column("research_tasks", "provider_mode")
