"""Store the question that determines a research task's specialist plan."""

import sqlalchemy as sa
from alembic import op

revision = "ebf114a82d33"
down_revision = "c4d5e6f7a8b9"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("research_tasks", sa.Column("question", sa.String(300), nullable=True))


def downgrade():
    op.drop_column("research_tasks", "question")
