"""Does a campaign apply to a purchase made with a given card?

The answer is not just yes or no: when it does not apply, the reason is kept, because the
user needs it ("this card is excluded", "only online") and because "spend 500 TL more"
is a useful suggestion, not just a failure.
"""

import enum
from dataclasses import dataclass
from decimal import Decimal

from app.engine.enums import Channel
from app.engine.types import CampaignRule, Purchase


class Reason(enum.StrEnum):
    """Why a campaign does not apply, checked in this order."""

    OTHER_TARGET = "other_target"
    NOT_STARTED = "not_started"
    ENDED = "ended"
    OTHER_CHANNEL = "other_channel"
    CARD_NOT_INCLUDED = "card_not_included"
    BELOW_MIN_SPEND = "below_min_spend"


@dataclass(frozen=True, slots=True)
class Check:
    # None: the campaign applies.
    reason: Reason | None = None
    # With BELOW_MIN_SPEND: how much more must be spent to reach the minimum.
    shortfall: Decimal | None = None

    @property
    def applies(self) -> bool:
        return self.reason is None


APPLIES = Check()


def targets(campaign: CampaignRule, purchase: Purchase) -> bool:
    """A merchant campaign needs that merchant; a category campaign covers every merchant
    in the category, and purchases where only the category is known."""
    if campaign.merchant_id is not None:
        return campaign.merchant_id == purchase.merchant_id
    return campaign.category_id == purchase.category_id


def check(campaign: CampaignRule, purchase: Purchase, card_id: int) -> Check:
    # Target first: a campaign for another merchant is not worth mentioning at all.
    if not targets(campaign, purchase):
        return Check(Reason.OTHER_TARGET)
    # Both ends inclusive, as banks announce them ("1-31 December").
    if purchase.on < campaign.starts_at:
        return Check(Reason.NOT_STARTED)
    if purchase.on > campaign.ends_at:
        return Check(Reason.ENDED)
    if campaign.channel != Channel.ANY and campaign.channel != purchase.channel:
        return Check(Reason.OTHER_CHANNEL)
    if card_id not in campaign.card_ids:
        return Check(Reason.CARD_NOT_INCLUDED)
    # A cumulative minimum ("toplamda") is also checked against this purchase alone: the
    # engine does not know earlier purchases yet, so it cannot promise more.
    if campaign.min_spend is not None and purchase.amount < campaign.min_spend:
        return Check(Reason.BELOW_MIN_SPEND, shortfall=campaign.min_spend - purchase.amount)
    return APPLIES
