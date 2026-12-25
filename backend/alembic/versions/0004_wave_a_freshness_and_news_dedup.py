"""Wave A: Add cache input/methodology/period versioning on agent_results and story_fingerprint dedup constraint on financial_news

Revision ID: 0004_wave_a_freshness_dedup
Revises: 0003_search_action_idempotency
Create Date: 2026-12-07 10:55:00
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0004_wave_a_freshness_dedup"
down_revision: Union[str, Sequence[str], None] = "0003_search_action_idempotency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "financial_news",
        sa.Column("story_fingerprint", sa.String(64), nullable=True),
    )
    op.create_index("ix_financial_news_story_fingerprint", "financial_news", ["story_fingerprint"])
    op.create_unique_constraint(
        "uq_stock_news_story_fingerprint",
        "financial_news",
        ["stock_id", "story_fingerprint"],
    )

    op.add_column(
        "agent_results",
        sa.Column("input_version", sa.String(128), nullable=True),
    )
    op.add_column(
        "agent_results",
        sa.Column("methodology_version", sa.String(32), nullable=True),
    )
    op.add_column(
        "agent_results",
        sa.Column("analysis_period", sa.String(32), nullable=True),
    )
    op.create_index("ix_agent_results_input_version", "agent_results", ["input_version"])
    op.create_index("ix_agent_results_methodology_version", "agent_results", ["methodology_version"])
    op.create_index("ix_agent_results_analysis_period", "agent_results", ["analysis_period"])


def downgrade() -> None:
    op.drop_index("ix_agent_results_analysis_period", table_name="agent_results")
    op.drop_index("ix_agent_results_methodology_version", table_name="agent_results")
    op.drop_index("ix_agent_results_input_version", table_name="agent_results")
    op.drop_column("agent_results", "analysis_period")
    op.drop_column("agent_results", "methodology_version")
    op.drop_column("agent_results", "input_version")

    op.drop_constraint("uq_stock_news_story_fingerprint", "financial_news", type_="unique")
    op.drop_index("ix_financial_news_story_fingerprint", table_name="financial_news")
    op.drop_column("financial_news", "story_fingerprint")
