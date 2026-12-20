from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class UserCard(Base):
    """A catalog card that a user carries. Recommendations compare only these cards."""

    __tablename__ = "user_cards"

    # The pair is the primary key: a card is in a user's wallet once or not at all.
    # The account owns its rows (CASCADE); a catalog card someone carries cannot be deleted
    # from under them (RESTRICT).
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    card_id: Mapped[int] = mapped_column(
        ForeignKey("cards.id", ondelete="RESTRICT"), primary_key=True, index=True
    )
