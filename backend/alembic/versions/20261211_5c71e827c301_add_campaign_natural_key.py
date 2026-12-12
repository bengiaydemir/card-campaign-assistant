"""add campaign natural key

Revision ID: 5c71e827c301
Revises: dd6be9cc675d
Create Date: 2026-12-11 23:53:02.797271+00:00

(bank_id, source_url, title) identifies a campaign, so the seed loader can upsert it
(ON CONFLICT needs a unique constraint) and no path can store the same campaign twice.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "5c71e827c301"
down_revision: str | None = "dd6be9cc675d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_campaigns_bank_id_source_url_title"),
        "campaigns",
        ["bank_id", "source_url", "title"],
    )


def downgrade() -> None:
    op.drop_constraint(op.f("uq_campaigns_bank_id_source_url_title"), "campaigns", type_="unique")
