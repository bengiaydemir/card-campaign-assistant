"""Which of the user's cards earns the most on a purchase, best first, and which campaigns
a little more spending would unlock."""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from app.engine.enums import Payout
from app.engine.reward import installments, next_step, reward
from app.engine.rules import Check, Reason, check
from app.engine.types import CampaignRule, Purchase

# On an equal reward, the one closest to cash wins: a discount is taken off the price, a
# cashback lands on the statement, points are spent only at member merchants and expire.
PAYOUT_PREFERENCE = {Payout.DISCOUNT: 0, Payout.CASHBACK: 1, Payout.POINTS: 2}
# No reward, no payout: only installments.
NO_PAYOUT = len(PAYOUT_PREFERENCE)

# A campaign is worth suggesting when the missing amount is under this share of its
# minimum: 500 TL more on a 2,500 TL purchase is a tip, 2,000 TL more is a different purchase.
NEAR_MISS_SHARE = Decimal("0.25")


@dataclass(frozen=True, slots=True)
class Offer:
    """A campaign that applies to the purchase when paid with this card."""

    campaign: CampaignRule
    card_id: int
    # TL; None when the campaign only gives installments.
    reward: Decimal | None
    # At the cash price; None when the campaign gives none.
    installments: int | None = None


@dataclass(frozen=True, slots=True)
class NearMiss:
    """A campaign that a little more spending would unlock: its minimum, or the next step of
    a tiered campaign that already applies (then it comes with an Offer for the same card)."""

    campaign: CampaignRule
    card_id: int
    # How much more to spend.
    shortfall: Decimal
    # The whole reward and installments on a purchase of exactly that amount, not only the
    # extra.
    reward: Decimal | None
    installments: int | None = None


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
                offers.append(
                    Offer(
                        campaign,
                        card_id,
                        reward(campaign, purchase),
                        installments(campaign, purchase),
                    )
                )
            if near_miss := _near_miss(campaign, purchase, card_id, result):
                near_misses.append(near_miss)
    return Recommendation(
        offers=tuple(sorted(offers, key=_best_first)),
        near_misses=tuple(sorted(near_misses, key=_best_first)),
    )


def _near_miss(
    campaign: CampaignRule, purchase: Purchase, card_id: int, result: Check
) -> NearMiss | None:
    if result.applies:
        # Only the next step: two steps up is a different purchase.
        target = next_step(campaign, purchase.amount)
    elif result.reason is Reason.BELOW_MIN_SPEND:
        # The minimum is checked last, so every other rule already passed.
        target = campaign.min_spend
    else:
        return None
    if target is None:
        return None
    shortfall = target - purchase.amount
    if shortfall >= target * NEAR_MISS_SHARE:
        return None
    at_target = replace(purchase, amount=target)
    return NearMiss(
        campaign,
        card_id,
        shortfall,
        reward(campaign, at_target),
        installments(campaign, at_target),
    )


def _best_first(item: Offer | NearMiss) -> tuple[bool, Decimal, int, int, int, int]:
    """A reward first, the larger the better; on an equal reward, more installments, then
    the payout closest to cash. Campaigns that only give installments follow, most first.

    Installments are not turned into TL: that would need an interest rate the engine does not
    know, so a reward and installments are compared only when the rewards are equal.
    """
    payout = item.campaign.payout
    return (
        item.reward is None,
        -(item.reward or Decimal(0)),
        -(item.installments or 0),
        NO_PAYOUT if payout is None else PAYOUT_PREFERENCE[payout],
        # Ids last, only so that the same input always gives the same order.
        item.campaign.id,
        item.card_id,
    )
