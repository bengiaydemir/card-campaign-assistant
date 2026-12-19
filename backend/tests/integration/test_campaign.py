from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Bank,
    Campaign,
    CampaignTier,
    Card,
    Category,
    Channel,
    Merchant,
    Payout,
    RewardCalc,
    campaign_cards,
)

pytestmark = pytest.mark.integration


@pytest.fixture
async def bank(session: AsyncSession) -> Bank:
    bank = Bank(name="Test Bank")
    session.add(bank)
    await session.flush()
    return bank


@pytest.fixture
async def category(session: AsyncSession) -> Category:
    category = Category(name="Groceries")
    session.add(category)
    await session.flush()
    return category


@pytest.fixture
async def merchant(session: AsyncSession, category: Category) -> Merchant:
    merchant = Merchant(name="Test Market", category_id=category.id)
    session.add(merchant)
    await session.flush()
    return merchant


def make_campaign(bank: Bank, merchant: Merchant, **overrides: Any) -> Campaign:
    """A valid campaign; each test overrides only the field it is about."""
    fields: dict[str, Any] = {
        "bank_id": bank.id,
        "title": "10% off at Test Market",
        "merchant_id": merchant.id,
        "category_id": None,
        "reward_calc": RewardCalc.PERCENT,
        "payout": Payout.DISCOUNT,
        "reward_value": Decimal("10.00"),
        "min_spend": None,
        "min_spend_per_transaction": None,
        "max_reward": None,
        "installments": None,
        "channel": Channel.ANY,
        "starts_at": date(2026, 12, 1),
        "ends_at": date(2026, 12, 31),
        # example.com is reserved for documentation: tests never point at a real bank.
        "source_url": "https://example.com/campaigns/test",
        "requires_enrollment": True,
    }
    return Campaign(**(fields | overrides))


async def test_valid_campaign_is_saved(
    session: AsyncSession, bank: Bank, merchant: Merchant
) -> None:
    campaign = make_campaign(bank, merchant)
    session.add(campaign)
    await session.flush()

    stored = (
        await session.execute(
            text("SELECT reward_calc, payout, channel, reward_value FROM campaigns WHERE id = :id"),
            {"id": campaign.id},
        )
    ).one()
    assert tuple(stored) == ("percent", "discount", "any", Decimal("10.00"))


# A campaign that gives no reward: the three reward columns are NULL together.
NO_REWARD: dict[str, Any] = {"reward_calc": None, "payout": None, "reward_value": None}


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        pytest.param({"title": "   "}, "ck_campaigns_title_not_empty", id="blank-title"),
        pytest.param({"merchant_id": None}, "ck_campaigns_one_target", id="no-target"),
        pytest.param(
            {"reward_value": Decimal("0")}, "ck_campaigns_reward_value_positive", id="zero-reward"
        ),
        pytest.param(
            {"reward_value": Decimal("100.01")},
            "ck_campaigns_percent_at_most_100",
            id="percent-over-100",
        ),
        pytest.param(
            {"min_spend": Decimal("0"), "min_spend_per_transaction": True},
            "ck_campaigns_min_spend_positive",
            id="zero-min-spend",
        ),
        pytest.param(
            {"min_spend": Decimal("500")},
            "ck_campaigns_min_spend_scope_matches",
            id="min-spend-without-scope",
        ),
        pytest.param(
            {"min_spend_per_transaction": True},
            "ck_campaigns_min_spend_scope_matches",
            id="scope-without-min-spend",
        ),
        pytest.param(
            {"max_reward": Decimal("0")}, "ck_campaigns_max_reward_positive", id="zero-max-reward"
        ),
        pytest.param(
            {"ends_at": date(2026, 11, 30)}, "ck_campaigns_valid_date_range", id="ends-before-start"
        ),
        pytest.param({"bank_id": -1}, "fk_campaigns_bank_id_banks", id="unknown-bank"),
        pytest.param({**NO_REWARD}, "ck_campaigns_gives_something", id="gives-nothing"),
        pytest.param({"payout": None}, "ck_campaigns_reward_complete", id="reward-without-payout"),
        pytest.param(
            {"reward_calc": None, "installments": 6},
            "ck_campaigns_reward_complete",
            id="reward-without-calc",
        ),
        pytest.param(
            {**NO_REWARD, "installments": 6, "max_reward": Decimal("500")},
            "ck_campaigns_max_reward_needs_reward",
            id="cap-without-reward",
        ),
        pytest.param(
            {"installments": 1}, "ck_campaigns_installments_in_range", id="one-installment"
        ),
        pytest.param(
            {"installments": 37}, "ck_campaigns_installments_in_range", id="too-many-installments"
        ),
        pytest.param(
            {"source_url": "http://example.com/campaigns/test"},
            "ck_campaigns_source_url_https",
            id="plain-http-source",
        ),
        pytest.param(
            {"source_url": "javascript:alert(1)"},
            "ck_campaigns_source_url_https",
            id="javascript-source",
        ),
    ],
)
async def test_invalid_campaign_is_rejected(
    session: AsyncSession,
    bank: Bank,
    merchant: Merchant,
    overrides: dict[str, Any],
    constraint: str,
) -> None:
    session.add(make_campaign(bank, merchant, **overrides))

    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()


async def test_campaign_with_two_targets_is_rejected(
    session: AsyncSession, bank: Bank, merchant: Merchant, category: Category
) -> None:
    session.add(make_campaign(bank, merchant, category_id=category.id))

    with pytest.raises(IntegrityError, match="ck_campaigns_one_target"):
        await session.flush()


async def test_category_campaign_is_saved(
    session: AsyncSession, bank: Bank, merchant: Merchant, category: Category
) -> None:
    campaign = make_campaign(bank, merchant, merchant_id=None, category_id=category.id)
    session.add(campaign)
    await session.flush()

    assert campaign.id is not None


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"reward_value": Decimal("100")}, id="percent-exactly-100"),
        pytest.param({"ends_at": date(2026, 12, 1)}, id="single-day"),
        pytest.param(
            {"reward_calc": RewardCalc.FIXED, "reward_value": Decimal("150")},
            id="fixed-over-100",
        ),
        pytest.param({"payout": Payout.POINTS}, id="percent-paid-in-points"),
        pytest.param(
            {"min_spend": Decimal("17500"), "min_spend_per_transaction": True},
            id="min-spend-per-transaction",
        ),
        pytest.param(
            {"min_spend": Decimal("3000"), "min_spend_per_transaction": False},
            id="min-spend-cumulative",
        ),
        # "100 TL for every 3,000 TL, up to 1,000 TL": a cap above the reward means it repeats.
        pytest.param(
            {
                "reward_calc": RewardCalc.FIXED,
                "payout": Payout.POINTS,
                "reward_value": Decimal("100"),
                "min_spend": Decimal("3000"),
                "min_spend_per_transaction": True,
                "max_reward": Decimal("1000"),
            },
            id="repeating-fixed-reward",
        ),
        # 6 installments at the cash price and no reward at all.
        pytest.param({**NO_REWARD, "installments": 6}, id="installments-only"),
        pytest.param({"installments": 3}, id="reward-and-installments"),
        pytest.param({**NO_REWARD, "installments": 2}, id="fewest-installments"),
        pytest.param({**NO_REWARD, "installments": 36}, id="most-installments"),
    ],
)
async def test_boundary_campaign_is_accepted(
    session: AsyncSession, bank: Bank, merchant: Merchant, overrides: dict[str, Any]
) -> None:
    campaign = make_campaign(bank, merchant, **overrides)
    session.add(campaign)
    await session.flush()

    assert campaign.id is not None


# The ORM refuses unknown enum members before any SQL is sent, so raw SQL checks that the
# database enforces the allowed values on its own (data loaded by other means).
@pytest.mark.parametrize(
    ("column", "constraint"),
    [
        pytest.param("reward_calc", "ck_campaigns_reward_calc", id="reward-calc"),
        pytest.param("payout", "ck_campaigns_payout", id="payout"),
    ],
)
async def test_unknown_enum_value_is_rejected_by_database(
    session: AsyncSession, campaign: Campaign, column: str, constraint: str
) -> None:
    # column comes from the parametrize list above, never from input.
    statement = text(f"UPDATE campaigns SET {column} = 'miles' WHERE id = :id")  # noqa: S608

    with pytest.raises(IntegrityError, match=constraint):
        await session.execute(statement, {"id": campaign.id})


# ---------------------------------------------------------------- campaign_cards


@pytest.fixture
async def card(session: AsyncSession, bank: Bank) -> Card:
    card = Card(bank_id=bank.id, name="Test Card")
    session.add(card)
    await session.flush()
    return card


@pytest.fixture
async def campaign(session: AsyncSession, bank: Bank, merchant: Merchant) -> Campaign:
    campaign = make_campaign(bank, merchant)
    session.add(campaign)
    await session.flush()
    return campaign


@pytest.fixture
async def other_bank_card(session: AsyncSession) -> Card:
    other_bank = Bank(name="Other Bank")
    session.add(other_bank)
    await session.flush()
    card = Card(bank_id=other_bank.id, name="Other Card")
    session.add(card)
    await session.flush()
    return card


async def link(session: AsyncSession, campaign: Campaign, card: Card, bank_id: int) -> None:
    await session.execute(
        insert(campaign_cards).values(campaign_id=campaign.id, card_id=card.id, bank_id=bank_id)
    )


async def count_links(session: AsyncSession) -> int:
    return await session.scalar(select(func.count()).select_from(campaign_cards)) or 0


async def test_card_of_same_bank_can_be_linked(
    session: AsyncSession, campaign: Campaign, card: Card
) -> None:
    await link(session, campaign, card, bank_id=campaign.bank_id)

    assert await count_links(session) == 1


# Whichever bank_id the link claims, one of the two composite foreign keys fails: there is
# no value that lets a campaign be linked to another bank's card.
@pytest.mark.parametrize(
    ("claimed_bank", "constraint"),
    [
        pytest.param("campaign", "fk_campaign_cards_card_id_cards", id="bank-of-campaign"),
        pytest.param("card", "fk_campaign_cards_campaign_id_campaigns", id="bank-of-card"),
    ],
)
async def test_card_of_another_bank_cannot_be_linked(
    session: AsyncSession,
    campaign: Campaign,
    other_bank_card: Card,
    claimed_bank: str,
    constraint: str,
) -> None:
    bank_id = campaign.bank_id if claimed_bank == "campaign" else other_bank_card.bank_id

    with pytest.raises(IntegrityError, match=constraint):
        await link(session, campaign, other_bank_card, bank_id=bank_id)


async def test_deleting_campaign_removes_its_links(
    session: AsyncSession, campaign: Campaign, card: Card
) -> None:
    await link(session, campaign, card, bank_id=campaign.bank_id)

    await session.delete(campaign)
    await session.flush()

    assert await count_links(session) == 0


async def test_linked_card_cannot_be_deleted(
    session: AsyncSession, campaign: Campaign, card: Card
) -> None:
    await link(session, campaign, card, bank_id=campaign.bank_id)

    await session.delete(card)
    with pytest.raises(IntegrityError, match="fk_campaign_cards_card_id_cards"):
        await session.flush()


# ---------------------------------------------------------------- campaign_tiers


async def count_tiers(session: AsyncSession) -> int:
    return int(await session.scalar(select(func.count()).select_from(CampaignTier)) or 0)


async def test_tier_is_saved(session: AsyncSession, campaign: Campaign) -> None:
    session.add(CampaignTier(campaign_id=campaign.id, min_spend=Decimal("5000"), reward_value=500))
    await session.flush()

    assert await count_tiers(session) == 1


@pytest.mark.parametrize(
    ("overrides", "constraint"),
    [
        pytest.param({"min_spend": 0}, "ck_campaign_tiers_min_spend_positive", id="zero-min"),
        pytest.param({"reward_value": 0}, "ck_campaign_tiers_reward_value_positive", id="zero"),
        pytest.param({"campaign_id": -1}, "fk_campaign_tiers_campaign_id_campaigns", id="orphan"),
        pytest.param(
            {"reward_value": None}, "ck_campaign_tiers_gives_something", id="gives-nothing"
        ),
        pytest.param(
            {"installments": 1}, "ck_campaign_tiers_installments_in_range", id="one-installment"
        ),
        pytest.param(
            {"installments": 37},
            "ck_campaign_tiers_installments_in_range",
            id="too-many-installments",
        ),
    ],
)
async def test_invalid_tier_is_rejected(
    session: AsyncSession, campaign: Campaign, overrides: dict[str, Any], constraint: str
) -> None:
    fields: dict[str, Any] = {
        "campaign_id": campaign.id,
        "min_spend": Decimal("5000"),
        "reward_value": Decimal("500"),
    }
    session.add(CampaignTier(**(fields | overrides)))

    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()


# "3.000 TL'ye 3 taksit, 6.000 TL'ye 6 taksit": a step may give only installments.
async def test_installment_tier_is_saved(session: AsyncSession, campaign: Campaign) -> None:
    session.add(CampaignTier(campaign_id=campaign.id, min_spend=Decimal("6000"), installments=6))
    await session.flush()

    assert await count_tiers(session) == 1


async def test_two_tiers_at_the_same_amount_are_rejected(
    session: AsyncSession, campaign: Campaign
) -> None:
    statement = insert(CampaignTier).values(
        campaign_id=campaign.id, min_spend=Decimal("5000"), reward_value=Decimal("500")
    )
    await session.execute(statement)

    with pytest.raises(IntegrityError, match="pk_campaign_tiers"):
        await session.execute(statement)


async def test_deleting_campaign_removes_its_tiers(
    session: AsyncSession, campaign: Campaign
) -> None:
    session.add(CampaignTier(campaign_id=campaign.id, min_spend=Decimal("5000"), reward_value=500))
    await session.flush()

    await session.delete(campaign)
    await session.flush()

    assert await count_tiers(session) == 0
