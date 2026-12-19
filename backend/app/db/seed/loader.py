"""Write validated seed data to the database.

Every row is upserted on its natural key (the names the files use), so running the seed
again updates what changed and never makes copies. A campaign's card list is replaced with
the one in the file. Nothing is ever deleted: campaigns that are in the database but not
in the files are only reported, because other writers (the collection worker, later) add
campaigns too, and expired ones are filtered by their dates anyway.

The caller owns the transaction: apply_seed never commits, so a failure anywhere leaves
the database as it was.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import Base
from app.db.seed.schemas import AllExceptSeed, CampaignSeed, SeedData
from app.models import Bank, Campaign, CampaignTier, Card, Category, Merchant, campaign_cards


@dataclass
class SeedReport:
    banks: int = 0
    cards: int = 0
    categories: int = 0
    merchants: int = 0
    campaigns: int = 0
    campaign_cards: int = 0
    campaign_tiers: int = 0
    # (bank, title) of campaigns in the database that the files do not mention.
    not_in_files: list[tuple[str, str]] = field(default_factory=list)


def selected_cards(campaign: CampaignSeed, bank_cards: list[str]) -> list[str]:
    """Resolve "all" and {all_except: [...]} against the bank's cards in the files."""
    if campaign.cards == "all":
        return list(bank_cards)
    if isinstance(campaign.cards, AllExceptSeed):
        excluded = set(campaign.cards.all_except)
        return [card for card in bank_cards if card not in excluded]
    return list(campaign.cards)


async def upsert(
    session: AsyncSession, model: type[Base], values: dict[str, Any], key: Sequence[str]
) -> int:
    """Insert a row, or update the existing row with the same key; return its id.

    The key columns must have a unique constraint (ON CONFLICT needs one). DO UPDATE is used
    even when only the key is given, rather than DO NOTHING, because only then does
    RETURNING give the id of a row that already existed.
    """
    statement = pg_insert(model).values(**values)
    update = {column: statement.excluded[column] for column in values if column not in key}
    if not update:
        update = {key[-1]: statement.excluded[key[-1]]}
    result = await session.execute(
        statement.on_conflict_do_update(index_elements=list(key), set_=update).returning(
            model.__table__.c.id
        )
    )
    return int(result.scalar_one())


async def apply_seed(session: AsyncSession, data: SeedData) -> SeedReport:
    report = SeedReport()

    bank_ids: dict[str, int] = {}
    card_ids: dict[tuple[str, str], int] = {}
    for bank in data.banks:
        bank_ids[bank.name] = await upsert(session, Bank, {"name": bank.name}, key=["name"])
        report.banks += 1
        for card in bank.cards:
            card_ids[(bank.name, card)] = await upsert(
                session,
                Card,
                {"bank_id": bank_ids[bank.name], "name": card},
                key=["bank_id", "name"],
            )
            report.cards += 1

    category_ids: dict[str, int] = {}
    merchant_ids: dict[str, int] = {}
    for category in data.categories:
        category_ids[category.name] = await upsert(
            session, Category, {"name": category.name}, key=["name"]
        )
        report.categories += 1
        for merchant in category.merchants:
            # A merchant moved to another category in the file moves in the database too.
            merchant_ids[merchant] = await upsert(
                session,
                Merchant,
                {"name": merchant, "category_id": category_ids[category.name]},
                key=["name"],
            )
            report.merchants += 1

    cards_by_bank = {bank.name: bank.cards for bank in data.banks}
    for campaign in data.campaigns:
        bank_id = bank_ids[campaign.bank]
        min_spend = campaign.min_spend
        reward = campaign.reward
        campaign_id = await upsert(
            session,
            Campaign,
            {
                "bank_id": bank_id,
                "source_url": campaign.source_url,
                "title": campaign.title,
                "merchant_id": merchant_ids[campaign.merchant] if campaign.merchant else None,
                "category_id": category_ids[campaign.category] if campaign.category else None,
                "reward_calc": reward.calc if reward else None,
                "payout": reward.payout if reward else None,
                "reward_value": reward.value if reward else None,
                "installments": campaign.installments,
                "min_spend": min_spend.amount if min_spend else None,
                "min_spend_per_transaction": min_spend.per_transaction if min_spend else None,
                "max_reward": campaign.max_reward,
                "channel": campaign.channel,
                "starts_at": campaign.starts_at,
                "ends_at": campaign.ends_at,
                "requires_enrollment": campaign.requires_enrollment,
            },
            key=["bank_id", "source_url", "title"],
        )
        report.campaigns += 1

        # The file is the truth for this campaign's cards: replace, do not merge.
        await session.execute(
            delete(campaign_cards).where(campaign_cards.c.campaign_id == campaign_id)
        )
        rows = [
            {
                "campaign_id": campaign_id,
                "card_id": card_ids[(campaign.bank, card)],
                "bank_id": bank_id,
            }
            for card in selected_cards(campaign, cards_by_bank[campaign.bank])
        ]
        if rows:
            await session.execute(insert(campaign_cards), rows)
        report.campaign_cards += len(rows)

        # The same for its tiers: a step removed from the file is removed here too.
        await session.execute(delete(CampaignTier).where(CampaignTier.campaign_id == campaign_id))
        tiers = [
            {
                "campaign_id": campaign_id,
                "min_spend": tier.min_spend,
                "reward_value": tier.value,
                "installments": tier.installments,
            }
            for tier in campaign.tiers
        ]
        if tiers:
            await session.execute(insert(CampaignTier), tiers)
        report.campaign_tiers += len(tiers)

    in_files = {(bank_ids[c.bank], c.source_url, c.title) for c in data.campaigns}
    existing = await session.execute(
        select(Bank.name, Campaign.title, Campaign.bank_id, Campaign.source_url)
        .join(Bank, Bank.id == Campaign.bank_id)
        .order_by(Bank.name, Campaign.title)
    )
    report.not_in_files = [
        (bank, title)
        for bank, title, bank_id, source_url in existing
        if (bank_id, source_url, title) not in in_files
    ]
    return report
