import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Date, Enum, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Money and rates are exact decimals, never floats: NUMERIC(12, 2) holds up to 9,999,999,999.99.
MONEY = Numeric(12, 2)


class RewardType(enum.StrEnum):
    PERCENT_DISCOUNT = "percent_discount"
    FIXED_CASHBACK = "fixed_cashback"
    POINTS = "points"


class Channel(enum.StrEnum):
    ONLINE = "online"
    IN_STORE = "in_store"
    ANY = "any"


def _enum_column(enum_class: type[enum.StrEnum], name: str) -> Enum:
    # Stored as VARCHAR + CHECK instead of a native PostgreSQL ENUM type: adding a value later is
    # a plain constraint change in a migration, not an ALTER TYPE that Alembic cannot autogenerate.
    return Enum(
        enum_class,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )


class Campaign(Base):
    __tablename__ = "campaigns"
    __table_args__ = (
        CheckConstraint("length(btrim(title)) > 0", name="title_not_empty"),
        # A campaign targets exactly one thing: a single merchant or a whole category.
        CheckConstraint("num_nonnulls(merchant_id, category_id) = 1", name="one_target"),
        CheckConstraint("reward_value > 0", name="reward_value_positive"),
        CheckConstraint(
            "reward_type <> 'percent_discount' OR reward_value <= 100",
            name="percent_at_most_100",
        ),
        # NULL means "no minimum" / "no cap"; 0 is rejected so there is only one way to say it.
        CheckConstraint("min_spend IS NULL OR min_spend > 0", name="min_spend_positive"),
        CheckConstraint("max_reward IS NULL OR max_reward > 0", name="max_reward_positive"),
        CheckConstraint("ends_at >= starts_at", name="valid_date_range"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bank_id: Mapped[int] = mapped_column(ForeignKey("banks.id", ondelete="RESTRICT"), index=True)
    title: Mapped[str] = mapped_column(String(200))

    merchant_id: Mapped[int | None] = mapped_column(
        ForeignKey("merchants.id", ondelete="RESTRICT"), index=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )

    reward_type: Mapped[RewardType] = mapped_column(_enum_column(RewardType, "reward_type"))
    reward_value: Mapped[Decimal] = mapped_column(MONEY)
    min_spend: Mapped[Decimal | None] = mapped_column(MONEY)
    max_reward: Mapped[Decimal | None] = mapped_column(MONEY)
    channel: Mapped[Channel] = mapped_column(_enum_column(Channel, "channel"))

    # Inclusive on both ends, as banks announce them ("1-31 December").
    starts_at: Mapped[date] = mapped_column(Date)
    ends_at: Mapped[date] = mapped_column(Date)
