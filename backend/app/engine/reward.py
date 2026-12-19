"""How much a campaign is worth for a purchase, in TL.

Only call this for a campaign that applies (rules.check): it does not check again.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.engine.enums import RewardCalc
from app.engine.types import CampaignRule, Purchase

KURUS = Decimal("0.01")


def reward(campaign: CampaignRule, purchase: Purchase) -> Decimal:
    value = _value_reached(campaign, purchase.amount)
    percent = campaign.reward_calc == RewardCalc.PERCENT
    amount = purchase.amount * value / 100 if percent else value
    # The cap ("en fazla 150 TL") holds whatever the calculation.
    if campaign.max_reward is not None:
        amount = min(amount, campaign.max_reward)
    # Rounded to kuruş, half up, as a statement shows it.
    return amount.quantize(KURUS, rounding=ROUND_HALF_UP)


def next_step(campaign: CampaignRule, amount: Decimal) -> Decimal | None:
    """The spending that reaches the next step of a tiered campaign, or None at the top."""
    return next((tier.min_spend for tier in campaign.tiers if tier.min_spend > amount), None)


def _value_reached(campaign: CampaignRule, amount: Decimal) -> Decimal:
    # The highest step the purchase reaches; the campaign's own value is the first step.
    value = campaign.reward_value
    for tier in campaign.tiers:
        if amount < tier.min_spend:
            break
        value = tier.reward_value
    return value
