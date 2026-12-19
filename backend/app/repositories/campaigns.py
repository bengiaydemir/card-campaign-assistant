"""Load campaigns from the database in the shape the engine works with."""

from collections import defaultdict

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.types import CampaignRule, Purchase, Tier
from app.models import Bank, Campaign, CampaignTier, campaign_cards


async def campaigns_for(session: AsyncSession, purchase: Purchase) -> list[CampaignRule]:
    """Campaigns running on the purchase date that target its merchant or category.

    Only a coarse filter, so the database does not return every campaign: the engine still
    checks every rule itself. Channel, cards and minimum spend stay out of the query, because
    a campaign that fails only the minimum is still worth suggesting.
    """
    # A category campaign covers every merchant in it. Without a known merchant, only the
    # category can match: comparing merchant_id to NULL here would select category campaigns
    # of every other category too.
    target = Campaign.category_id == purchase.category_id
    if purchase.merchant_id is not None:
        target = or_(target, Campaign.merchant_id == purchase.merchant_id)

    rows = (
        await session.execute(
            select(Campaign, Bank.name)
            .join(Bank, Bank.id == Campaign.bank_id)
            .where(
                target,
                Campaign.starts_at <= purchase.on,
                Campaign.ends_at >= purchase.on,
            )
            .order_by(Campaign.id)
        )
    ).all()
    if not rows:
        return []

    campaign_ids = [campaign.id for campaign, _ in rows]
    card_ids = await _card_ids(session, campaign_ids)
    tiers = await _tiers(session, campaign_ids)
    rules = (
        _to_rule(campaign, bank, card_ids.get(campaign.id, frozenset()), tiers.get(campaign.id, ()))
        for campaign, bank in rows
    )
    return [rule for rule in rules if rule is not None]


async def _card_ids(session: AsyncSession, campaign_ids: list[int]) -> dict[int, frozenset[int]]:
    links = await session.execute(
        select(campaign_cards.c.campaign_id, campaign_cards.c.card_id).where(
            campaign_cards.c.campaign_id.in_(campaign_ids)
        )
    )
    found: defaultdict[int, set[int]] = defaultdict(set)
    for campaign_id, card_id in links:
        found[campaign_id].add(card_id)
    return {campaign_id: frozenset(cards) for campaign_id, cards in found.items()}


async def _tiers(session: AsyncSession, campaign_ids: list[int]) -> dict[int, tuple[Tier, ...]]:
    rows = await session.execute(
        select(CampaignTier.campaign_id, CampaignTier.min_spend, CampaignTier.reward_value)
        .where(CampaignTier.campaign_id.in_(campaign_ids))
        # Lowest first, as CampaignRule expects.
        .order_by(CampaignTier.campaign_id, CampaignTier.min_spend)
    )
    found: defaultdict[int, list[Tier]] = defaultdict(list)
    for campaign_id, min_spend, reward_value in rows:
        # Steps of campaigns that only give installments: those campaigns are skipped too.
        if reward_value is not None:
            found[campaign_id].append(Tier(min_spend, reward_value))
    return {campaign_id: tuple(steps) for campaign_id, steps in found.items()}


def _to_rule(
    campaign: Campaign, bank: str, card_ids: frozenset[int], tiers: tuple[Tier, ...]
) -> CampaignRule | None:
    # The engine does not rank campaigns that only give installments yet: they are skipped.
    # The database keeps the three reward columns all set or all NULL.
    if campaign.reward_calc is None or campaign.payout is None or campaign.reward_value is None:
        return None
    return CampaignRule(
        id=campaign.id,
        bank=bank,
        title=campaign.title,
        merchant_id=campaign.merchant_id,
        category_id=campaign.category_id,
        reward_calc=campaign.reward_calc,
        payout=campaign.payout,
        reward_value=campaign.reward_value,
        min_spend=campaign.min_spend,
        min_spend_per_transaction=campaign.min_spend_per_transaction,
        max_reward=campaign.max_reward,
        channel=campaign.channel,
        starts_at=campaign.starts_at,
        ends_at=campaign.ends_at,
        requires_enrollment=campaign.requires_enrollment,
        source_url=campaign.source_url,
        card_ids=card_ids,
        tiers=tiers,
    )
