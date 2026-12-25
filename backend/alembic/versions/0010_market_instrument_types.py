"""Add instrument_type discriminator to stocks so market indices reuse market_prices cleanly

Revision ID: 0010_market_instrument_types
Revises: 0009_assistant_copilot
Create Date: 2026-12-22 23:25:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0010_market_instrument_types"
down_revision: Union[str, Sequence[str], None] = "0009_assistant_copilot"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "stocks",
        sa.Column(
            "instrument_type",
            sa.String(length=24),
            nullable=False,
            server_default="EQUITY",
        ),
    )
    op.create_index("ix_stocks_instrument_type", "stocks", ["instrument_type"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_stocks_instrument_type", table_name="stocks")
    op.drop_column("stocks", "instrument_type")
