from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed.__main__ import main
from app.db.seed.loader import apply_seed, selected_cards
from app.db.seed.schemas import CampaignSeed, SeedData
from app.models import (
    Campaign,
    CampaignTier,
    Card,
    Category,
    Merchant,
    Payout,
    RewardCalc,
    campaign_cards,
)

pytestmark = pytest.mark.integration

URL = "https://example.com/campaigns/test"


def campaign(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "bank": "Test Bank",
        "title": "100 TL at Test Market",
        "merchant": "Test Market",
        "reward": {"calc": "fixed", "payout": "points", "value": 100},
        "min_spend": {"amount": 1000, "per_transaction": True},
        "max_reward": 100,
        "channel": "any",
        "starts_at": "2026-12-01",
        "ends_at": "2026-12-31",
        "requires_enrollment": True,
        "cards": "all",
        # example.com is reserved for documentation: tests never point at a real bank.
        "source_url": URL,
    }
    return fields | overrides


def seed(**overrides: Any) -> SeedData:
    data: dict[str, Any] = {
        "banks": [{"name": "Test Bank", "cards": ["Gold", "Silver", "Debit"]}],
        "categories": [
            {"name": "Groceries", "merchants": ["Test Market"]},
            {"name": "Clothing", "merchants": []},
        ],
        "campaigns": [campaign()],
    }
    return SeedData.model_validate(data | overrides)


async def count(session: AsyncSession, table: Any) -> int:
    return await session.scalar(select(func.count()).select_from(table)) or 0


async def linked_cards(session: AsyncSession) -> set[str]:
    rows = await session.scalars(
        select(Card.name).join(campaign_cards, campaign_cards.c.card_id == Card.id)
    )
    return set(rows)


async def test_seed_is_written(session: AsyncSession) -> None:
    report = await apply_seed(session, seed())

    stored = (await session.scalars(select(Campaign))).one()
    assert (report.banks, report.cards, report.campaigns, report.campaign_cards) == (1, 3, 1, 3)
    assert stored.reward_value == 100
    assert stored.min_spend_per_transaction is True
    assert await linked_cards(session) == {"Gold", "Silver", "Debit"}


async def test_running_twice_makes_no_copies(session: AsyncSession) -> None:
    await apply_seed(session, seed())
    first_id = await session.scalar(select(Campaign.id))

    await apply_seed(session, seed())

    assert await count(session, Campaign) == 1
    assert await count(session, Card) == 3
    assert await count(session, campaign_cards) == 3
    assert await session.scalar(select(Campaign.id)) == first_id


async def test_changed_campaign_is_updated(session: AsyncSession) -> None:
    await apply_seed(session, seed())

    changed = campaign(
        reward={"calc": "percent", "payout": "cashback", "value": 5},
        min_spend=None,
        max_reward=None,
    )
    await apply_seed(session, seed(campaigns=[changed]))

    stored = (await session.scalars(select(Campaign))).one()
    await session.refresh(stored)
    assert (stored.reward_calc, stored.payout, stored.reward_value) == (
        RewardCalc.PERCENT,
        Payout.CASHBACK,
        Decimal("5"),
    )
    assert (stored.min_spend, stored.min_spend_per_transaction, stored.max_reward) == (
        None,
        None,
        None,
    )


async def test_card_list_is_replaced_not_merged(session: AsyncSession) -> None:
    await apply_seed(session, seed())

    await apply_seed(session, seed(campaigns=[campaign(cards={"all_except": ["Debit"]})]))

    assert await linked_cards(session) == {"Gold", "Silver"}


async def stored_tiers(session: AsyncSession) -> list[tuple[Decimal, Decimal | None]]:
    rows = await session.execute(
        select(CampaignTier.min_spend, CampaignTier.reward_value).order_by(CampaignTier.min_spend)
    )
    return [(spend, value) for spend, value in rows]


def tiered(*tiers: tuple[int, int]) -> dict[str, Any]:
    return campaign(
        max_reward=1000, tiers=[{"min_spend": spend, "value": value} for spend, value in tiers]
    )


async def test_tiers_are_written(session: AsyncSession) -> None:
    report = await apply_seed(session, seed(campaigns=[tiered((2000, 250), (5000, 1000))]))

    assert report.campaign_tiers == 2
    assert await stored_tiers(session) == [
        (Decimal("2000"), Decimal("250")),
        (Decimal("5000"), Decimal("1000")),
    ]


async def test_tiers_are_replaced_not_merged(session: AsyncSession) -> None:
    await apply_seed(session, seed(campaigns=[tiered((2000, 250), (5000, 1000))]))

    await apply_seed(session, seed(campaigns=[tiered((3000, 400))]))
    assert await stored_tiers(session) == [(Decimal("3000"), Decimal("400"))]

    await apply_seed(session, seed())
    assert await stored_tiers(session) == []


async def test_installment_campaign_is_written(session: AsyncSession) -> None:
    installments_only = campaign(
        reward=None,
        max_reward=None,
        installments=2,
        tiers=[{"min_spend": 3000, "installments": 3}, {"min_spend": 6000, "installments": 6}],
    )
    await apply_seed(session, seed(campaigns=[installments_only]))

    stored = (await session.execute(select(Campaign.reward_value, Campaign.installments))).one()
    assert tuple(stored) == (None, 2)
    steps = await session.execute(
        select(
            CampaignTier.min_spend, CampaignTier.reward_value, CampaignTier.installments
        ).order_by(CampaignTier.min_spend)
    )
    assert [tuple(step) for step in steps] == [
        (Decimal("3000"), None, 3),
        (Decimal("6000"), None, 6),
    ]


async def test_merchant_moves_with_its_category(session: AsyncSession) -> None:
    await apply_seed(session, seed())

    moved = [
        {"name": "Groceries", "merchants": []},
        {"name": "Clothing", "merchants": ["Test Market"]},
    ]
    await apply_seed(session, seed(categories=moved))

    category = await session.scalar(
        select(Category.name).join(Merchant, Merchant.category_id == Category.id)
    )
    assert category == "Clothing"


async def test_campaign_missing_from_files_is_reported_not_deleted(
    session: AsyncSession,
) -> None:
    await apply_seed(session, seed())

    report = await apply_seed(session, seed(campaigns=[campaign(title="Another campaign")]))

    assert report.not_in_files == [("Test Bank", "100 TL at Test Market")]
    assert await count(session, Campaign) == 2


# ---------------------------------------------------------------- helpers and entry point


@pytest.mark.parametrize(
    ("cards", "expected"),
    [
        pytest.param("all", ["Gold", "Silver", "Debit"], id="all"),
        pytest.param({"all_except": ["Debit"]}, ["Gold", "Silver"], id="all-except"),
        pytest.param(["Silver"], ["Silver"], id="named"),
    ],
)
def test_selected_cards(cards: Any, expected: list[str]) -> None:
    parsed = CampaignSeed.model_validate(campaign(cards=cards))

    assert selected_cards(parsed, ["Gold", "Silver", "Debit"]) == expected


async def test_invalid_files_write_nothing(tmp_path: Path) -> None:
    # Validation fails before any connection is opened, so this cannot touch a database.
    (tmp_path / "banks.yaml").write_text("- name: Test Bank\n  cards: []\n", encoding="utf-8")
    (tmp_path / "categories.yaml").write_text("", encoding="utf-8")
    (tmp_path / "campaigns.yaml").write_text("", encoding="utf-8")

    assert await main(tmp_path) == 1
