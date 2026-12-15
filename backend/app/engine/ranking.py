"""Which of the user's cards earns the most on a purchase, best first."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from app.engine.enums import Payout
from app.engine.reward import reward
from app.engine.rules import check
from app.engine.types import CampaignRule, Purchase

# On an equal reward, the one closest to cash wins: a discount is taken off the price, a
# cashback lands on the statement, points are spent only at member merchants and expire.
PAYOUT_PREFERENCE = {Payout.DISCOUNT: 0, Payout.CASHBACK: 1, Payout.POINTS: 2}


@dataclass(frozen=True, slots=True)
class Offer:
    """A campaign that applies to the purchase when paid with this card."""

    campaign: CampaignRule
    card_id: int
    reward: Decimal


def rank(
    purchase: Purchase, campaigns: Iterable[CampaignRule], card_ids: Iterable[int]
) -> list[Offer]:
    cards = sorted(set(card_ids))
    offers = [
        Offer(campaign, card_id, reward(campaign, purchase))
        for campaign in campaigns
        for card_id in cards
        if check(campaign, purchase, card_id).applies
    ]
    # Ids last, only so that the same input always gives the same order.
    offers.sort(
        key=lambda offer: (
            -offer.reward,
            PAYOUT_PREFERENCE[offer.campaign.payout],
            offer.campaign.id,
            offer.card_id,
        )
    )
    return offers
