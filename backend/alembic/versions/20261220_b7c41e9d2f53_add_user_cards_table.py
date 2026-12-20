"""add user cards table

Revision ID: b7c41e9d2f53
Revises: e9a3ea4db51a
Create Date: 2026-12-20 17:10:00.000000+00:00

The catalog cards each user carries: recommendations compare only these.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "b7c41e9d2f53"
down_revision: str | None = "e9a3ea4db51a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_cards",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("card_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["card_id"],
            ["cards.id"],
            name=op.f("fk_user_cards_card_id_cards"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_cards_user_id_users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "card_id", name=op.f("pk_user_cards")),
    )
    # The primary key's index starts with user_id; this one serves the RESTRICT check when
    # a card is deleted, which would otherwise scan the whole table.
    op.create_index(op.f("ix_user_cards_card_id"), "user_cards", ["card_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_cards_card_id"), table_name="user_cards")
    op.drop_table("user_cards")
