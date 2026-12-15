"""How much a campaign is worth for a purchase, in TL.

Only call this for a campaign that applies (rules.check): it does not check again.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.engine.enums import RewardCalc
from app.engine.types import CampaignRule, Purchase

KURUS = Decimal("0.01")


def reward(campaign: CampaignRule, purchase: Purchase) -> Decimal:
    if campaign.reward_calc == RewardCalc.PERCENT:
        amount = purchase.amount * campaign.reward_value / 100
    else:
        amount = campaign.reward_value
    # The cap ("en fazla 150 TL") holds whatever the calculation.
    if campaign.max_reward is not None:
        amount = min(amount, campaign.max_reward)
    # Rounded to kuruş, half up, as a statement shows it.
    return amount.quantize(KURUS, rounding=ROUND_HALF_UP)
