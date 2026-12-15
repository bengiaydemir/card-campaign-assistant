"""Which of the user's cards earns the most on a purchase, best first, and which campaigns
a little more spending would unlock."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from app.engine.enums import Payout
from app.engine.reward import reward
from app.engine.rules import Check, Reason, check
from app.engine.types import CampaignRule, Purchase

# On an equal reward, the one closest to cash wins: a discount is taken off the price, a
# cashback lands on the statement, points are spent only at member merchants and expire.
PAYOUT_PREFERENCE = {Payout.DISCOUNT: 0, Payout.CASHBACK: 1, Payout.POINTS: 2}

# A campaign is worth suggesting when the missing amount is under this share of its
# minimum: 500 TL more on a 2,500 TL purchase is a tip, 2,000 TL more is a different purchase.
NEAR_MISS_SHARE = Decimal("0.25")


@dataclass(frozen=True, slots=True)
class Offer:
    """A campaign that applies to the purchase when paid with this card."""

    campaign: CampaignRule
    card_id: int
    reward: Decimal

    @property
    def paid_in_points(self) -> bool:
        """The reward is not cash: it cannot be withdrawn, is spent only at member
        merchants and expires. The user must be told so next to the TL amount."""
        return self.campaign.payout == Payout.POINTS


@dataclass(frozen=True, slots=True)
class NearMiss:
    """A campaign that would apply if the purchase reached its minimum."""

    campaign: CampaignRule
    card_id: int
    # How much more to spend.
    shortfall: Decimal
    # The reward on a purchase of exactly the minimum.
    reward: Decimal


@dataclass(frozen=True, slots=True)
class Recommendation:
    offers: tuple[Offer, ...]
    near_misses: tuple[NearMiss, ...]


def recommend(
    purchase: Purchase, campaigns: Iterable[CampaignRule], card_ids: Iterable[int]
) -> Recommendation:
    cards = sorted(set(card_ids))
    offers: list[Offer] = []
    near_misses: list[NearMiss] = []
    for campaign in campaigns:
        for card_id in cards:
            result = check(campaign, purchase, card_id)
            if result.applies:
                offers.append(Offer(campaign, card_id, reward(campaign, purchase)))
            elif near_miss := _near_miss(campaign, purchase, card_id, result):
                near_misses.append(near_miss)
    return Recommendation(
        offers=tuple(sorted(offers, key=_best_first)),
        near_misses=tuple(sorted(near_misses, key=_best_first)),
    )


def _near_miss(
    campaign: CampaignRule, purchase: Purchase, card_id: int, result: Check
) -> NearMiss | None:
    # The minimum is checked last, so every other rule already passed.
    shortfall = result.shortfall
    if result.reason is not Reason.BELOW_MIN_SPEND or shortfall is None:
        return None
    minimum = purchase.amount + shortfall
    if shortfall >= minimum * NEAR_MISS_SHARE:
        return None
    at_minimum = replace(purchase, amount=minimum)
    return NearMiss(campaign, card_id, shortfall, reward(campaign, at_minimum))


def _best_first(item: Offer | NearMiss) -> tuple[Decimal, int, int, int]:
    # Ids last, only so that the same input always gives the same order.
    return (
        -item.reward,
        PAYOUT_PREFERENCE[item.campaign.payout],
        item.campaign.id,
        item.card_id,
    )
