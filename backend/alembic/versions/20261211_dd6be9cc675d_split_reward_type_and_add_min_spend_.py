"""split reward type and add min spend scope

Revision ID: dd6be9cc675d
Revises: e2a8cefea185
Create Date: 2026-12-11 23:10:09.095641+00:00

reward_type mixed two independent things, so it becomes reward_calc (percent | fixed) and
payout (points | cashback | discount). min_spend_per_transaction records whether the
minimum is per transaction ("tek seferde") or cumulative ("toplamda").
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "dd6be9cc675d"
down_revision: str | None = "e2a8cefea185"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Dropped explicitly before its column: PostgreSQL would drop it silently with the
    # column, and the migration should say what it removes.
    op.drop_constraint(op.f("ck_campaigns_percent_at_most_100"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_reward_type"), "campaigns", type_="check")
    op.drop_column("campaigns", "reward_type")

    # Plain VARCHAR + named CHECK, which is what the model's non-native Enum produces;
    # written out by hand so the constraints do not depend on add_column emitting them.
    # NOT NULL without a default: fine while campaigns is empty (no real data yet).
    op.add_column("campaigns", sa.Column("reward_calc", sa.String(length=20), nullable=False))
    op.add_column("campaigns", sa.Column("payout", sa.String(length=20), nullable=False))
    op.add_column("campaigns", sa.Column("min_spend_per_transaction", sa.Boolean(), nullable=True))

    # Added by hand: autogenerate does not detect check constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_campaigns_reward_calc"), "campaigns", "reward_calc IN ('percent', 'fixed')"
    )
    op.create_check_constraint(
        op.f("ck_campaigns_payout"), "campaigns", "payout IN ('points', 'cashback', 'discount')"
    )
    op.create_check_constraint(
        op.f("ck_campaigns_percent_at_most_100"),
        "campaigns",
        "reward_calc <> 'percent' OR reward_value <= 100",
    )
    op.create_check_constraint(
        op.f("ck_campaigns_min_spend_scope_matches"),
        "campaigns",
        "(min_spend IS NULL) = (min_spend_per_transaction IS NULL)",
    )


def downgrade() -> None:
    # Reverse of upgrade, restoring reward_type with the constraints it had.
    op.drop_constraint(op.f("ck_campaigns_min_spend_scope_matches"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_percent_at_most_100"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_payout"), "campaigns", type_="check")
    op.drop_constraint(op.f("ck_campaigns_reward_calc"), "campaigns", type_="check")
    op.drop_column("campaigns", "min_spend_per_transaction")
    op.drop_column("campaigns", "payout")
    op.drop_column("campaigns", "reward_calc")

    op.add_column("campaigns", sa.Column("reward_type", sa.String(length=20), nullable=False))
    op.create_check_constraint(
        op.f("ck_campaigns_reward_type"),
        "campaigns",
        "reward_type IN ('percent_discount', 'fixed_cashback', 'points')",
    )
    op.create_check_constraint(
        op.f("ck_campaigns_percent_at_most_100"),
        "campaigns",
        "reward_type <> 'percent_discount' OR reward_value <= 100",
    )
