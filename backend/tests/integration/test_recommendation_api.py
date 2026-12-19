from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.models import Card, Merchant
from tests.integration.test_recommendation_service import CARD, MARKET, campaign, id_of, load

pytestmark = pytest.mark.integration

URL = "/api/v1/recommendations"


@pytest.fixture
async def api(app: FastAPI, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    """A client whose requests use the test's session, so they see its rows and everything
    is rolled back afterwards."""

    async def test_session() -> AsyncIterator[AsyncSession]:
        yield session

    app.dependency_overrides[get_session] = test_session
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


async def body(session: AsyncSession, **overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "amount": "1200",
        "on": "2026-12-15",
        "channel": "in_store",
        "merchant_id": await id_of(session, Merchant, MARKET),
        "card_ids": [await id_of(session, Card, CARD)],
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
