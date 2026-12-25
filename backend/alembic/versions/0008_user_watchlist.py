"""Add user_id + stock_id personal stock watchlist table

Revision ID: 0008_user_watchlist
Revises: 0007_m3_report_grounding
Create Date: 2026-12-21 17:10:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0008_user_watchlist"
down_revision: Union[str, Sequence[str], None] = "0007_m3_report_grounding"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "watchlist_items",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("stock_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["stock_id"], ["stocks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "stock_id", name="uq_watchlist_user_stock"),
    )
    op.create_index("ix_watchlist_items_id", "watchlist_items", ["id"], unique=False)
    op.create_index("ix_watchlist_items_user_id", "watchlist_items", ["user_id"], unique=False)
    op.create_index("ix_watchlist_items_stock_id", "watchlist_items", ["stock_id"], unique=False)
    op.create_index("ix_watchlist_items_created_at", "watchlist_items", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_watchlist_items_created_at", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_stock_id", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_user_id", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_id", table_name="watchlist_items")
    op.drop_table("watchlist_items")
