import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Numeric,
    String,
    Table,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

# Defined in the engine, which must not depend on SQLAlchemy; the columns store their values.
from app.engine.enums import Channel, Payout, RewardCalc

# Money and rates are exact decimals, never floats: NUMERIC(12, 2) holds up to 9,999,999,999.99.
MONEY = Numeric(12, 2)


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
        # A campaign gives a reward, interest-free installments, or both; never nothing.
        CheckConstraint(
            "reward_value IS NOT NULL OR installments IS NOT NULL", name="gives_something"
        ),
        # A reward is described in full or not at all: a value without its calc is unreadable.
        CheckConstraint(
            "num_nonnulls(reward_calc, payout, reward_value) IN (0, 3)", name="reward_complete"
        ),
        CheckConstraint("reward_value > 0", name="reward_value_positive"),
        CheckConstraint(
            "reward_calc <> 'percent' OR reward_value <= 100",
            name="percent_at_most_100",
        ),
        # NULL means "no minimum" / "no cap"; 0 is rejected so there is only one way to say it.
        CheckConstraint("min_spend IS NULL OR min_spend > 0", name="min_spend_positive"),
        # Per-transaction vs cumulative only means something when there is a minimum.
        CheckConstraint(
            "(min_spend IS NULL) = (min_spend_per_transaction IS NULL)",
            name="min_spend_scope_matches",
        ),
        CheckConstraint("max_reward IS NULL OR max_reward > 0", name="max_reward_positive"),
        CheckConstraint(
            "max_reward IS NULL OR reward_value IS NOT NULL", name="max_reward_needs_reward"
        ),
        # 1 installment is paying in full. The upper bound only catches typos: real offers
        # go up to 36.
        CheckConstraint("installments BETWEEN 2 AND 36", name="installments_in_range"),
        CheckConstraint("ends_at >= starts_at", name="valid_date_range"),
        # The app shows this as a link: only https, so a javascript: or data: URL can never
        # reach a user's browser even if bad data gets into the table.
        CheckConstraint("source_url LIKE 'https://%'", name="source_url_https"),
        # Target of campaign_cards' composite foreign key (see card.py for the same pattern).
        UniqueConstraint("id", "bank_id"),
        # A campaign's natural key: one page can announce several campaigns, so the URL
        # alone is not enough. Re-loading the same campaign updates it instead of copying it.
        UniqueConstraint("bank_id", "source_url", "title"),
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

    # All three NULL for a campaign that only gives installments.
    reward_calc: Mapped[RewardCalc | None] = mapped_column(_enum_column(RewardCalc, "reward_calc"))
    payout: Mapped[Payout | None] = mapped_column(_enum_column(Payout, "payout"))
    # A percentage when reward_calc is percent, otherwise TL.
    reward_value: Mapped[Decimal | None] = mapped_column(MONEY)
    min_spend: Mapped[Decimal | None] = mapped_column(MONEY)
    # True: one transaction must reach min_spend ("tek seferde"); False: spending adds up
    # ("toplamda"). A reward that repeats ("her 3.000 TL'ye 100 TL, en fazla 1.000 TL") is
    # fixed + per transaction + max_reward above reward_value.
    min_spend_per_transaction: Mapped[bool | None]
    max_reward: Mapped[Decimal | None] = mapped_column(MONEY)
    # Total number of installments at the cash price ("peşin 6 taksit"), with or
    # without a reward. "+3 taksit" offers are not stored: the total depends on the merchant's
    # usual installments, which are not known here.
    installments: Mapped[int | None]
    channel: Mapped[Channel] = mapped_column(_enum_column(Channel, "channel"))

    # Inclusive on both ends, as banks announce them ("1-31 December").
    starts_at: Mapped[date] = mapped_column(Date)
    ends_at: Mapped[date] = mapped_column(Date)

    # Where the terms were read, so every campaign can be checked against its source.
    source_url: Mapped[str] = mapped_column(String(500))
    # Most bank campaigns pay nothing unless the customer joins (app, SMS) before spending:
    # the recommendation must say so.
    requires_enrollment: Mapped[bool]


class CampaignTier(Base):
    """A higher step of a tiered campaign ("3.000 TL'ye 300 TL, 5.000 TL'ye 500 TL", or
    "3.000 TL'ye 3 taksit, 6.000 TL'ye 6 taksit").

    The campaign's own min_spend, reward_value and installments are the first step; only the
    higher ones are stored here, so no amount is kept twice. A purchase earns the highest step
    it reaches, its reward calculated as the campaign's reward_calc says.

    Rules across rows (a step needs a campaign minimum; amounts rise from step to step; a step
    gives the same kinds of benefit as its campaign) are checked by the seed validation: a
    CHECK constraint can only see its own row.
    """

    __tablename__ = "campaign_tiers"
    __table_args__ = (
        CheckConstraint("min_spend > 0", name="min_spend_positive"),
        CheckConstraint(
            "reward_value IS NOT NULL OR installments IS NOT NULL", name="gives_something"
        ),
        CheckConstraint("reward_value > 0", name="reward_value_positive"),
        CheckConstraint("installments BETWEEN 2 AND 36", name="installments_in_range"),
    )

    # A step means nothing without its campaign, so it goes with it. The primary key also
    # rules out two steps at the same amount.
    campaign_id: Mapped[int] = mapped_column(
        ForeignKey("campaigns.id", ondelete="CASCADE"), primary_key=True
    )
    min_spend: Mapped[Decimal] = mapped_column(MONEY, primary_key=True)
    reward_value: Mapped[Decimal | None] = mapped_column(MONEY)
    installments: Mapped[int | None]


# Which cards a campaign is valid on: banks often exclude some of their own cards (business,
# debit, co-branded). bank_id is repeated here so that both foreign keys can include it: the
# database itself then rejects linking a campaign to another bank's card.
campaign_cards = Table(
    "campaign_cards",
    Base.metadata,
    Column("campaign_id", Integer, primary_key=True),
    Column("card_id", Integer, primary_key=True, index=True),
    Column("bank_id", Integer, nullable=False),
    # A link means nothing without its campaign, so it goes with it.
    ForeignKeyConstraint(
        ["campaign_id", "bank_id"], ["campaigns.id", "campaigns.bank_id"], ondelete="CASCADE"
    ),
    # A card that campaigns still point at cannot be deleted by accident.
    ForeignKeyConstraint(
        ["card_id", "bank_id"], ["cards.id", "cards.bank_id"], ondelete="RESTRICT"
    ),
)
