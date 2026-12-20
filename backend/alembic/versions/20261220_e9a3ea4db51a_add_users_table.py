"""add users table

Revision ID: e9a3ea4db51a
Revises: 8b1d4e2f6a90
Create Date: 2026-12-20 00:52:21.251116+00:00

Accounts: a username and an Argon2id password hash, no personal data.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "e9a3ea4db51a"
down_revision: str | None = "8b1d4e2f6a90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=32), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "password_hash LIKE '$argon2id$%'", name=op.f("ck_users_password_hash_argon2id")
        ),
        sa.CheckConstraint("username ~ '^[a-z0-9_]{3,32}$'", name=op.f("ck_users_username_format")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("username", name=op.f("uq_users_username")),
    )


def downgrade() -> None:
    op.drop_table("users")
