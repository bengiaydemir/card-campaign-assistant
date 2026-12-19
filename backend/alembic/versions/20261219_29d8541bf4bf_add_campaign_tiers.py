"""add campaign tiers

Revision ID: 29d8541bf4bf
Revises: 5c71e827c301
Create Date: 2026-12-19 01:08:29.465597+00:00

Tiered campaigns ("3.000 TL'ye 300 TL, 5.000 TL'ye 500 TL"): the campaign row keeps the first
step, this table holds the higher ones.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "29d8541bf4bf"
down_revision: str | None = "5c71e827c301"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "campaign_tiers",
        sa.Column("campaign_id", sa.Integer(), nullable=False),
        sa.Column("min_spend", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("reward_value", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.CheckConstraint("min_spend > 0", name=op.f("ck_campaign_tiers_min_spend_positive")),
        sa.CheckConstraint(
            "reward_value > 0", name=op.f("ck_campaign_tiers_reward_value_positive")
        ),
        sa.ForeignKeyConstraint(
            ["campaign_id"],
            ["campaigns.id"],
            name=op.f("fk_campaign_tiers_campaign_id_campaigns"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("campaign_id", "min_spend", name=op.f("pk_campaign_tiers")),
    )


def downgrade() -> None:
    op.drop_table("campaign_tiers")
