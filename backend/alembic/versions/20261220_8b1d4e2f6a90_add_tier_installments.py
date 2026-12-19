"""add tier installments

Revision ID: 8b1d4e2f6a90
Revises: 36473196377b
Create Date: 2026-12-20 13:00:00.000000+00:00

Installment offers step up with spending too ("1.500 TL'ye 2 taksit, 3.000 TL'ye 3, 6.000 TL'ye
6"), so a tier can give installments, a reward, or both.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "8b1d4e2f6a90"
down_revision: str | None = "36473196377b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("campaign_tiers", sa.Column("installments", sa.Integer(), nullable=True))
    op.alter_column("campaign_tiers", "reward_value", nullable=True)

    # Added by hand: autogenerate does not detect check constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_campaign_tiers_gives_something"),
        "campaign_tiers",
        "reward_value IS NOT NULL OR installments IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_campaign_tiers_installments_in_range"),
        "campaign_tiers",
        "installments BETWEEN 2 AND 36",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_campaign_tiers_installments_in_range"), "campaign_tiers", type_="check"
    )
    op.drop_constraint(op.f("ck_campaign_tiers_gives_something"), "campaign_tiers", type_="check")
    # Fails while installment-only steps exist, rather than deleting them silently.
    op.alter_column("campaign_tiers", "reward_value", nullable=False)
    op.drop_column("campaign_tiers", "installments")
