from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bank, Campaign, Category, Channel, Merchant, RewardType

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
        "reward_type": RewardType.PERCENT_DISCOUNT,
        "reward_value": Decimal("10.00"),
        "min_spend": None,
        "max_reward": None,
        "channel": Channel.ANY,
        "starts_at": date(2026, 12, 1),
        "ends_at": date(2026, 12, 31),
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
            text("SELECT reward_type, channel, reward_value FROM campaigns WHERE id = :id"),
            {"id": campaign.id},
        )
    ).one()
    assert tuple(stored) == ("percent_discount", "any", Decimal("10.00"))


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
            {"min_spend": Decimal("0")}, "ck_campaigns_min_spend_positive", id="zero-min-spend"
        ),
        pytest.param(
            {"max_reward": Decimal("0")}, "ck_campaigns_max_reward_positive", id="zero-max-reward"
        ),
        pytest.param(
            {"ends_at": date(2026, 11, 30)}, "ck_campaigns_valid_date_range", id="ends-before-start"
        ),
        pytest.param({"bank_id": -1}, "fk_campaigns_bank_id_banks", id="unknown-bank"),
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
            {"reward_type": RewardType.FIXED_CASHBACK, "reward_value": Decimal("150")},
            id="cashback-over-100",
        ),
    ],
)
async def test_boundary_campaign_is_accepted(
    session: AsyncSession, bank: Bank, merchant: Merchant, overrides: dict[str, Any]
) -> None:
    campaign = make_campaign(bank, merchant, **overrides)
    session.add(campaign)
    await session.flush()

    assert campaign.id is not None
