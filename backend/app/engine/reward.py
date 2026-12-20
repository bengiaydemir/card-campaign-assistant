"""What a campaign gives for a purchase: a reward in TL, installments, or both.

Only call these for a campaign that applies (rules.check): they do not check again.
"""

from decimal import ROUND_HALF_UP, Decimal

from app.engine.enums import RewardCalc
from app.engine.types import CampaignRule, Purchase, Tier

KURUS = Decimal("0.01")


def reward(campaign: CampaignRule, purchase: Purchase) -> Decimal | None:
    """The reward in TL, or None for a campaign that only gives installments."""
    value = _reached(campaign, purchase.amount).reward_value
    if value is None:
        return None
    percent = campaign.reward_calc == RewardCalc.PERCENT
    amount = purchase.amount * value / 100 if percent else value
    # The cap ("en fazla 150 TL") holds whatever the calculation.
    if campaign.max_reward is not None:
        amount = min(amount, campaign.max_reward)
    # Rounded to kuruş, half up, as a statement shows it.
    return amount.quantize(KURUS, rounding=ROUND_HALF_UP)


def installments(campaign: CampaignRule, purchase: Purchase) -> int | None:
    """The installments at the cash price, or None for a campaign that gives none."""
    return _reached(campaign, purchase.amount).installments


def next_step(campaign: CampaignRule, amount: Decimal) -> Decimal | None:
    """The spending that reaches the next step of a tiered campaign, or None at the top."""
    return next((tier.min_spend for tier in campaign.tiers if tier.min_spend > amount), None)


def _reached(campaign: CampaignRule, amount: Decimal) -> Tier:
    # The highest step the purchase reaches; the campaign's own values are the first step.
    step = Tier(campaign.min_spend or Decimal(0), campaign.reward_value, campaign.installments)
    for tier in campaign.tiers:
        if amount < tier.min_spend:
            break
        step = tier
    return step
