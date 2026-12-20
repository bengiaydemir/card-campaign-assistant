"""The engine's input: what is being bought, and the campaigns that might apply.

Merchants, categories and cards are referred to by database id: names are for people,
ids are what the rules compare.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import pairwise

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
class Tier:
    """A higher step of a tiered campaign: spending min_spend earns reward_value,
    installments, or both: the same kinds as its campaign."""

    min_spend: Decimal
    reward_value: Decimal | None
    installments: int | None = None


@dataclass(frozen=True, slots=True)
class CampaignRule:
    """A campaign as the engine sees it: only what the rules and the result need."""

    id: int
    bank: str
    title: str
    # Exactly one target, as in the database.
    merchant_id: int | None
    category_id: int | None
    # All three None for a campaign that only gives installments.
    reward_calc: RewardCalc | None
    payout: Payout | None
    reward_value: Decimal | None
    min_spend: Decimal | None
    min_spend_per_transaction: bool | None
    max_reward: Decimal | None
    channel: Channel
    starts_at: date
    ends_at: date
    requires_enrollment: bool
    source_url: str
    card_ids: frozenset[int]
    # The steps above the first one (min_spend, reward_value, installments), lowest first.
    tiers: tuple[Tier, ...] = ()
    # Total installments at the cash price ("peşin 6 taksit"); None for none.
    installments: int | None = None

    def __post_init__(self) -> None:
        # What the database and the seed validation already guarantee, checked again so no
        # caller can break it silently.
        reward = (self.reward_calc, self.payout, self.reward_value)
        if any(part is None for part in reward) and any(part is not None for part in reward):
            raise ValueError("a reward needs its calc, payout and value together")
        if self.reward_value is None and self.installments is None:
            raise ValueError("a campaign gives a reward, installments or both")
        if not self.tiers:
            return
        # Every step gives the same kinds of benefit: the engine reads a missing one as None.
        for tier in self.tiers:
            if (tier.reward_value is None) != (self.reward_value is None) or (
                tier.installments is None
            ) != (self.installments is None):
                raise ValueError("a tier gives the same kinds of benefit as its campaign")
        # The reward walks up the steps and stops at the last one reached.
        if self.min_spend is None:
            raise ValueError("a tiered campaign needs a min_spend: it is the first step")
        spends = [self.min_spend, *(tier.min_spend for tier in self.tiers)]
        if any(high <= low for low, high in pairwise(spends)):
            raise ValueError("tiers must rise above min_spend, lowest first")

    @property
    def paid_in_points(self) -> bool:
        """The reward is not cash: it cannot be withdrawn, is spent only at member
        merchants and expires. The user must be told so next to the TL amount."""
        return self.payout == Payout.POINTS
