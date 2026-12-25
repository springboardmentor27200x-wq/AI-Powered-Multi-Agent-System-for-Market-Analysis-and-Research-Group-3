"""Preserve the price capture time and the mode that requested it."""

import sqlalchemy as sa
from alembic import op

revision = "a221d74cb981"
down_revision = "15cdcdf9398b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("data_quality_reports", sa.Column("captured_at", sa.DateTime()))
    op.add_column("data_quality_reports", sa.Column("requested_mode", sa.String(16)))


def downgrade() -> None:
    with op.batch_alter_table("data_quality_reports") as batch:
        batch.drop_column("requested_mode")
        batch.drop_column("captured_at")
