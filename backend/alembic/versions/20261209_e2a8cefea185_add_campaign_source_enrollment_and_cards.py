"""add campaign source, enrollment and cards

Revision ID: e2a8cefea185
Revises: fc62d8f24806
Create Date: 2026-12-09 22:43:21.664892+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e2a8cefea185"
down_revision: str | None = "fc62d8f24806"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Hand-ordered: the composite foreign keys of campaign_cards need these unique
    # constraints to exist first, or PostgreSQL rejects them.
    op.create_unique_constraint(op.f("uq_campaigns_id_bank_id"), "campaigns", ["id", "bank_id"])
    op.create_unique_constraint(op.f("uq_cards_id_bank_id"), "cards", ["id", "bank_id"])

    # NOT NULL without a default: fine while campaigns is empty (no real data yet).
    op.add_column("campaigns", sa.Column("source_url", sa.String(length=500), nullable=False))
    op.add_column("campaigns", sa.Column("requires_enrollment", sa.Boolean(), nullable=False))
    # Added by hand: autogenerate does not detect check constraints on existing tables.
    op.create_check_constraint(
        op.f("ck_campaigns_source_url_https"), "campaigns", "source_url LIKE 'https://%'"
    )

    op.create_table(
        "campaign_cards",
        sa.Column("campaign_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.Column("bank_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["campaign_id", "bank_id"],
            ["campaigns.id", "campaigns.bank_id"],
            name=op.f("fk_campaign_cards_campaign_id_campaigns"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["card_id", "bank_id"],
            ["cards.id", "cards.bank_id"],
            name=op.f("fk_campaign_cards_card_id_cards"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("campaign_id", "card_id", name=op.f("pk_campaign_cards")),
    )
    op.create_index(op.f("ix_campaign_cards_card_id"), "campaign_cards", ["card_id"], unique=False)


def downgrade() -> None:
    # Reverse order of upgrade: the table goes before the constraints its foreign keys use.
    op.drop_index(op.f("ix_campaign_cards_card_id"), table_name="campaign_cards")
    op.drop_table("campaign_cards")
    op.drop_constraint(op.f("ck_campaigns_source_url_https"), "campaigns", type_="check")
    op.drop_column("campaigns", "requires_enrollment")
    op.drop_column("campaigns", "source_url")
    op.drop_constraint(op.f("uq_cards_id_bank_id"), "cards", type_="unique")
    op.drop_constraint(op.f("uq_campaigns_id_bank_id"), "campaigns", type_="unique")
