from sqlalchemy import CheckConstraint, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Card(Base):
    __tablename__ = "cards"
    __table_args__ = (
        UniqueConstraint("bank_id", "name"),
        # Redundant on its own (id is the primary key), but a composite foreign key can only
        # point at a unique constraint: campaign_cards uses it to enforce "same bank".
        UniqueConstraint("id", "bank_id"),
        CheckConstraint("length(btrim(name)) > 0", name="name_not_empty"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_id: Mapped[int] = mapped_column(ForeignKey("banks.id", ondelete="RESTRICT"))
    name: Mapped[str] = mapped_column(String(100))
