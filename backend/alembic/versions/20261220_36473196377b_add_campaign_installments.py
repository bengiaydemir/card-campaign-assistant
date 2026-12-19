"""add campaign installments

Revision ID: 36473196377b
Revises: 29d8541bf4bf
Create Date: 2026-12-20 12:00:00.000000+00:00

Campaigns can give interest-free installments ("peşin fiyatına 6 taksit"), with a reward or
on their own. The reward columns become nullable for campaigns that only give installments.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "36473196377b"
down_revision: str | None = "29d8541bf4bf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REWARD_COLUMNS = ("reward_calc", "payout", "reward_value")


def upgrade() -> None:
    op.add_column("campaigns", sa.Column("installments", sa.Integer(), nullable=True))
    for column in REWARD_COLUMNS:
        op.alter_column("campaigns", column, nullable=True)

    # Added by hand: autogenerate does not detect check constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_campaigns_gives_something"),
        "campaigns",
        "reward_value IS NOT NULL OR installments IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_campaigns_reward_complete"),
        "campaigns",
        "num_nonnulls(reward_calc, payout, reward_value) IN (0, 3)",
    )
    op.create_check_constraint(
        op.f("ck_campaigns_max_reward_needs_reward"),
        "campaigns",
        "max_reward IS NULL OR reward_value IS NOT NULL",
    )
    op.create_check_constraint(
        op.f("ck_campaigns_installments_in_range"),
        "campaigns",
        "installments BETWEEN 2 AND 36",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_campaigns_installments_in_range"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_max_reward_needs_reward"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_reward_complete"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_gives_something"), "campaigns", type_="check")
    # Fails while campaigns that only give installments exist: they have no reward to keep.
    # Deleting them here would lose data silently, so they must be removed on purpose first.
    for column in REWARD_COLUMNS:
        op.alter_column("campaigns", column, nullable=False)
    op.drop_column("campaigns", "installments")
