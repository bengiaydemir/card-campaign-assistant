from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed.loader import apply_seed
from app.db.seed.schemas import SeedData
from app.engine.enums import Payout
from app.models import Card, Category, Merchant, User, UserCard
from app.schemas.recommendation import RecommendationRequest
from app.services.recommendation import UnknownMerchantError, recommendations

pytestmark = pytest.mark.integration

# Names no real seed uses, so the tests find only their own rows.
BANK = "Service Test Bank"
GROCERIES = "Service Groceries"
MARKET = "Service Market"
CARD = "Service Gold"
# The same bank's other card, which the test user does not carry.
OTHER_CARD = "Service Platinum"
DECEMBER_15 = date(2026, 12, 15)


def campaign(title: str, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "bank": BANK,
        "title": title,
        # A category campaign: a merchant request reaches it only through the merchant's
        # category, which the service must look up.
        "category": GROCERIES,
        "reward": {"calc": "percent", "payout": "points", "value": 10},
        "min_spend": {"amount": 1000, "per_transaction": True},
        "max_reward": 150,
        "channel": "any",
        "starts_at": "2026-12-01",
        "ends_at": "2026-12-31",
        "requires_enrollment": True,
        "cards": [CARD],
        "source_url": "https://example.com/campaigns/service-test",
    }
    return fields | overrides


async def load(session: AsyncSession, *campaigns: dict[str, Any]) -> None:
    data = {
        "banks": [{"name": BANK, "cards": [CARD, OTHER_CARD]}],
        "categories": [{"name": GROCERIES, "merchants": [MARKET]}],
        "campaigns": list(campaigns),
    }
    await apply_seed(session, SeedData.model_validate(data))


async def id_of(session: AsyncSession, model: Any, name: str) -> int:
    found = await session.scalar(select(model.id).where(model.name == name))
    assert found is not None
    return int(found)


async def request(session: AsyncSession, **overrides: Any) -> RecommendationRequest:
    body: dict[str, Any] = {
        "amount": "1200",
        "on": DECEMBER_15.isoformat(),
        "channel": "in_store",
        "merchant_id": await id_of(session, Merchant, MARKET),
    }
    return RecommendationRequest.model_validate(body | overrides)


# A valid Argon2id PHC string: these users never log in.
SOME_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2hoYXNoaGFzaA"


async def user_carrying(session: AsyncSession, username: str, *cards: str) -> User:
    """A user whose wallet holds ``cards`` (names of cards already loaded)."""
    user = User(username=username, password_hash=SOME_HASH)
    session.add(user)
    await session.flush()
    for card in cards:
        session.add(UserCard(user_id=user.id, card_id=await id_of(session, Card, card)))
    await session.flush()
    return user


@pytest.fixture
async def user_id(session: AsyncSession) -> int:
    """A user carrying CARD. The bank and card are loaded first; each test's own load()
    adds its campaigns on top (the seed loader upserts, never deletes)."""
    await load(session)
    return (await user_carrying(session, "service_user", CARD)).id


async def test_merchant_reaches_its_category_campaign(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries"))

    result = await recommendations(session, await request(session), user_id)

    (offer,) = result.offers
    assert offer.title == "10% at Service Groceries"
    assert offer.bank == BANK
    assert offer.card_id == await id_of(session, Card, CARD)
    assert offer.reward == Decimal("120.00")
    assert offer.payout is Payout.POINTS
    assert offer.paid_in_points is True
    assert offer.requires_enrollment is True
    assert offer.ends_at == date(2026, 12, 31)
    assert offer.source_url == "https://example.com/campaigns/service-test"
    assert result.near_misses == []


async def test_category_alone_is_enough(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries"))
    category_id = await id_of(session, Category, GROCERIES)

    result = await recommendations(
        session, await request(session, merchant_id=None, category_id=category_id), user_id
    )

    assert [offer.title for offer in result.offers] == ["10% at Service Groceries"]


async def test_unknown_merchant_is_refused(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries"))
    # The largest id a client may send: no test or seed creates that many merchants.
    with pytest.raises(UnknownMerchantError):
        await recommendations(session, await request(session, merchant_id=2_147_483_647), user_id)


async def test_little_more_spending_is_suggested(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries"))

    result = await recommendations(session, await request(session, amount="900"), user_id)

    assert result.offers == []
    (near_miss,) = result.near_misses
    assert near_miss.shortfall == Decimal("100")
    # Earned on a purchase of exactly the 1,000 TL minimum.
    assert near_miss.reward == Decimal("100.00")
    assert near_miss.paid_in_points is True


async def test_omitted_date_means_today(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("Only in January", starts_at="2027-01-01", ends_at="2027-01-31"))
    body = await request(session, on=None)

    in_december = await recommendations(session, body, user_id, today=DECEMBER_15)
    in_january = await recommendations(session, body, user_id, today=date(2027, 1, 10))

    assert in_december.offers == []
    assert [offer.title for offer in in_january.offers] == ["Only in January"]


async def test_only_the_users_own_cards_are_compared(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries", cards=[OTHER_CARD]))
    owner = await user_carrying(session, "platinum_owner", OTHER_CARD)

    # The campaign is only for the other card: its owner gets it, this user does not.
    assert (await recommendations(session, await request(session), user_id)).offers == []
    mine = await recommendations(session, await request(session), owner.id)
    assert [offer.title for offer in mine.offers] == ["10% at Service Groceries"]


async def test_empty_wallet_finds_nothing(session: AsyncSession, user_id: int) -> None:
    await load(session, campaign("10% at Service Groceries"))
    nobody = await user_carrying(session, "empty_wallet")

    result = await recommendations(session, await request(session), nobody.id)

    assert (result.offers, result.near_misses) == ([], [])


async def test_empty_wallet_still_refuses_an_unknown_merchant(
    session: AsyncSession, user_id: int
) -> None:
    nobody = await user_carrying(session, "empty_wallet")

    with pytest.raises(UnknownMerchantError):
        await recommendations(session, await request(session, merchant_id=2_147_483_647), nobody.id)
