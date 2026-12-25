"""Add search_action_id and idempotency unique constraint to search_history

Revision ID: 0003_search_action_idempotency
Revises: 0002_phase0_auth
Create Date: 2026-12-04 13:00:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_search_action_idempotency"
down_revision: Union[str, Sequence[str], None] = "0002_phase0_auth"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "search_history",
        sa.Column("search_action_id", sa.String(64), nullable=True),
    )
    op.create_index("ix_search_history_search_action_id", "search_history", ["search_action_id"])
    op.create_unique_constraint(
        "uq_search_history_user_action",
        "search_history",
        ["user_id", "search_action_id"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_search_history_user_action", "search_history", type_="unique")
    op.drop_index("ix_search_history_search_action_id", table_name="search_history")
    op.drop_column("search_history", "search_action_id")
