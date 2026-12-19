from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed.loader import apply_seed
from app.db.seed.schemas import SeedData
from app.engine.enums import Channel, Payout, RewardCalc
from app.engine.types import CampaignRule, Purchase, Tier
from app.models import Campaign, CampaignTier, Card, Category, Merchant
from app.repositories.campaigns import campaigns_for

pytestmark = pytest.mark.integration

# Names no real seed uses, so the tests find only their own rows.
BANK = "Repo Test Bank"
GROCERIES, CLOTHING = "Repo Groceries", "Repo Clothing"
MARKET, OTHER_MARKET = "Repo Market", "Repo Other Market"
DECEMBER_15 = date(2026, 12, 15)


def campaign(title: str, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "bank": BANK,
        "title": title,
        "merchant": MARKET,
        "reward": {"calc": "percent", "payout": "cashback", "value": 10},
        "min_spend": {"amount": 1000, "per_transaction": True},
        "max_reward": 150,
        "channel": "online",
        "starts_at": "2026-12-01",
        "ends_at": "2026-12-31",
        "requires_enrollment": True,
        "cards": ["Repo Gold"],
        "source_url": "https://example.com/campaigns/repo-test",
    }
    return fields | overrides


async def load(session: AsyncSession, *campaigns: dict[str, Any]) -> None:
    data = {
        "banks": [{"name": BANK, "cards": ["Repo Gold", "Repo Debit"]}],
        "categories": [
            {"name": GROCERIES, "merchants": [MARKET, OTHER_MARKET]},
            {"name": CLOTHING, "merchants": []},
        ],
        "campaigns": list(campaigns),
    }
    await apply_seed(session, SeedData.model_validate(data))


async def id_of(session: AsyncSession, model: Any, name: str) -> int:
    found = await session.scalar(select(model.id).where(model.name == name))
    assert found is not None
    return int(found)


async def purchase(
    session: AsyncSession, merchant: str | None = MARKET, on: date = DECEMBER_15
) -> Purchase:
    return Purchase(
        amount=Decimal("500"),
        on=on,
        channel=Channel.IN_STORE,
        category_id=await id_of(session, Category, GROCERIES),
        merchant_id=None if merchant is None else await id_of(session, Merchant, merchant),
    )


def titles(rules: list[CampaignRule]) -> list[str]:
    return [rule.title for rule in rules]


async def test_campaign_is_loaded_with_every_field(session: AsyncSession) -> None:
    await load(session, campaign("10% at Repo Market"))

    (rule,) = await campaigns_for(session, await purchase(session))

    assert rule.bank == BANK
    assert rule.merchant_id == await id_of(session, Merchant, MARKET)
    assert rule.category_id is None
    assert (rule.reward_calc, rule.payout, rule.reward_value) == (
        RewardCalc.PERCENT,
        Payout.CASHBACK,
        Decimal("10"),
    )
    assert (rule.min_spend, rule.min_spend_per_transaction) == (Decimal("1000"), True)
    assert rule.max_reward == Decimal("150")
    assert rule.channel is Channel.ONLINE
    assert (rule.starts_at, rule.ends_at) == (date(2026, 12, 1), date(2026, 12, 31))
    assert rule.requires_enrollment is True
    assert rule.source_url == "https://example.com/campaigns/repo-test"
    assert rule.card_ids == frozenset({await id_of(session, Card, "Repo Gold")})
    assert rule.tiers == ()


async def test_tiers_are_loaded_lowest_first(session: AsyncSession) -> None:
    steps = [{"min_spend": 2000, "value": 15}, {"min_spend": 3000, "value": 20}]
    await load(session, campaign("Tiered", tiers=steps), campaign("Flat", merchant=OTHER_MARKET))

    (rule,) = await campaigns_for(session, await purchase(session))

    assert rule.tiers == (
        Tier(Decimal("2000"), Decimal("15")),
        Tier(Decimal("3000"), Decimal("20")),
    )


async def test_only_campaigns_for_the_merchant_or_its_category(session: AsyncSession) -> None:
    await load(
        session,
        campaign("At this market"),
        campaign("At the other market", merchant=OTHER_MARKET),
        campaign("Any grocery", merchant=None, category=GROCERIES),
        campaign("Any clothing", merchant=None, category=CLOTHING),
    )

    rules = await campaigns_for(session, await purchase(session))

    assert titles(rules) == ["At this market", "Any grocery"]


async def test_unknown_merchant_matches_only_its_category(session: AsyncSession) -> None:
    await load(
        session,
        campaign("At this market"),
        campaign("Any grocery", merchant=None, category=GROCERIES),
        campaign("Any clothing", merchant=None, category=CLOTHING),
    )

    rules = await campaigns_for(session, await purchase(session, merchant=None))

    assert titles(rules) == ["Any grocery"]


@pytest.mark.parametrize(
    ("on", "found"),
    [
        pytest.param(date(2026, 11, 30), False, id="day-before"),
        pytest.param(date(2026, 12, 1), True, id="first-day"),
        pytest.param(date(2026, 12, 31), True, id="last-day"),
        pytest.param(date(2027, 1, 1), False, id="day-after"),
    ],
)
async def test_only_campaigns_running_on_the_date(
    session: AsyncSession, on: date, found: bool
) -> None:
    await load(session, campaign("December only"))

    rules = await campaigns_for(session, await purchase(session, on=on))

    assert bool(rules) is found


async def test_rules_the_engine_checks_are_not_filtered(session: AsyncSession) -> None:
    # Online only, Repo Gold only, minimum 1,000 TL: the purchase (in store, 500 TL) fails all
    # three, but the engine decides that and explains why.
    await load(session, campaign("Strict"))

    assert titles(await campaigns_for(session, await purchase(session))) == ["Strict"]


async def test_campaign_that_only_gives_installments_is_skipped(session: AsyncSession) -> None:
    # The seed cannot load such a campaign yet, so its reward is removed after loading.
    await load(session, campaign("Installments only"), campaign("Cashback"))
    await session.execute(
        update(Campaign)
        .where(Campaign.title == "Installments only")
        .values(reward_calc=None, payout=None, reward_value=None, max_reward=None, installments=3)
    )
    installments_only = await session.scalar(
        select(Campaign.id).where(Campaign.title == "Installments only")
    )
    session.add(CampaignTier(campaign_id=installments_only, min_spend=6000, installments=6))
    await session.flush()

    assert titles(await campaigns_for(session, await purchase(session))) == ["Cashback"]
