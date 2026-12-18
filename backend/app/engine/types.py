"""The engine's input: what is being bought, and the campaigns that might apply.

Merchants, categories and cards are referred to by database id: names are for people,
ids are what the rules compare.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.engine.enums import Channel, Payout, RewardCalc


@dataclass(frozen=True, slots=True)
class Purchase:
    amount: Decimal
    on: date
    channel: Channel
    # Always known: the merchant's category, or the one the user picked ("Market").
    category_id: int
    # Unknown when the user only says where in general ("a market"), not which one.
    merchant_id: int | None = None

    def __post_init__(self) -> None:
        if self.amount <= 0:
            raise ValueError("a purchase amount must be positive")
        if self.channel == Channel.ANY:
            raise ValueError("a purchase happens either online or in a store")


@dataclass(frozen=True, slots=True)
class CampaignRule:
    """A campaign as the engine sees it: only what the rules and the result need."""

    id: int
    bank: str
    title: str
    # Exactly one target, as in the database.
    merchant_id: int | None
    category_id: int | None
    reward_calc: RewardCalc
    payout: Payout
    reward_value: Decimal
    min_spend: Decimal | None
    min_spend_per_transaction: bool | None
    max_reward: Decimal | None
    channel: Channel
    starts_at: date
    ends_at: date
    requires_enrollment: bool
    source_url: str
    card_ids: frozenset[int]

    @property
    def paid_in_points(self) -> bool:
        """The reward is not cash: it cannot be withdrawn, is spent only at member
        merchants and expires. The user must be told so next to the TL amount."""
        return self.payout == Payout.POINTS
