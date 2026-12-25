"""Directory ownership and independent caches for overlapping price windows."""

import sqlalchemy as sa
from alembic import op

revision = "f12d14aea450"
down_revision = "f01234ab56cd"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("instruments", sa.Column("directory", sa.String(16)))
    op.create_table(
        "price_snapshots",
        sa.Column("instrument_id", sa.Integer, sa.ForeignKey("instruments.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("period", sa.String(16), primary_key=True),
        sa.Column("feed", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("payload", sa.Text, nullable=False),
    )


def downgrade():
    op.drop_table("price_snapshots")
    op.drop_column("instruments", "directory")
