from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.tokens import create_access_token
from app.models import Merchant
from tests.integration.test_recommendation_service import (
    CARD,
    MARKET,
    campaign,
    id_of,
    load,
    user_carrying,
)

pytestmark = pytest.mark.integration

URL = "/api/v1/recommendations"


@pytest.fixture
async def api(api: AsyncClient, session: AsyncSession, test_settings: Settings) -> AsyncClient:
    """The shared client, signed in as a user carrying CARD."""
    await load(session)
    user = await user_carrying(session, "api_user", CARD)
    api.headers["Authorization"] = f"Bearer {create_access_token(user.id, test_settings)}"
    return api


async def body(session: AsyncSession, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "amount": "1200",
        "on": "2026-12-15",
        "channel": "in_store",
        "merchant_id": await id_of(session, Merchant, MARKET),
    }
    return fields | overrides


async def test_recommendation_is_returned(api: AsyncClient, session: AsyncSession) -> None:
    await load(session, campaign("10% at Service Groceries"))

    response = await api.post(URL, json=await body(session))

    assert response.status_code == 200
    (offer,) = response.json()["offers"]
    assert offer["title"] == "10% at Service Groceries"
    # Money travels as a string, so no client turns it into a float.
    assert offer["reward"] == "120.00"
    assert offer["payout"] == "points"
    assert offer["paid_in_points"] is True
    assert response.json()["near_misses"] == []


async def test_installments_are_returned_without_a_reward(
    api: AsyncClient, session: AsyncSession
) -> None:
    installments_only = campaign(
        "Installments at Service Groceries",
        reward=None,
        max_reward=None,
        installments=3,
        tiers=[{"min_spend": 1500, "installments": 6}],
    )
    await load(session, installments_only)

    # 1,200 TL reaches the first step (1,000 TL); the next is 300 TL away, under a quarter.
    response = await api.post(URL, json=await body(session))

    assert response.status_code == 200
    (offer,) = response.json()["offers"]
    assert (offer["reward"], offer["payout"], offer["installments"]) == (None, None, 3)
    assert offer["paid_in_points"] is False
    (near_miss,) = response.json()["near_misses"]
    assert (near_miss["shortfall"], near_miss["installments"]) == ("300.00", 6)


async def test_unknown_merchant_is_a_validation_error(
    api: AsyncClient, session: AsyncSession
) -> None:
    await load(session, campaign("10% at Service Groceries"))

    response = await api.post(URL, json=await body(session, merchant_id=2_147_483_647))

    assert response.status_code == 422
    # Shaped like every other validation error, and nothing about the input or the database.
    assert response.json() == {
        "detail": [
            {"type": "unknown_merchant", "loc": ["body", "merchant_id"], "msg": "unknown merchant"}
        ]
    }


async def test_recommendation_needs_a_signed_in_user(
    api: AsyncClient, session: AsyncSession
) -> None:
    del api.headers["Authorization"]

    response = await api.post(URL, json=await body(session))

    assert response.status_code == 401


async def test_cards_cannot_be_named_in_the_request(
    api: AsyncClient, session: AsyncSession
) -> None:
    # The old field is refused, not ignored: a client cannot pick cards it does not carry.
    response = await api.post(URL, json=await body(session, card_ids=[1]))

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    assert error["loc"] == ["body", "card_ids"]
