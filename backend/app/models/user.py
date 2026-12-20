from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# The same rule as the registration schema, enforced again by the database.
USERNAME_PATTERN = "^[a-z0-9_]{3,32}$"


class User(Base):
    """An account: a username and a password hash, nothing else.

    No email or real name is kept (data minimisation): the app does not need them, so a
    leak of this table exposes no contact details.
    """

    __tablename__ = "users"
    __table_args__ = (
        # Lower case ASCII letters, digits and underscores only: "Ali", "ali" and look-alike
        # Unicode letters can never be three different accounts.
        CheckConstraint(f"username ~ '{USERNAME_PATTERN}'", name="username_format"),
        # Argon2 PHC strings start with "$argon2": a plain password can never be stored here.
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="password_hash_argon2id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
