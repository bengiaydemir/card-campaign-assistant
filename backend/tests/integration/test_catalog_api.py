from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed.loader import apply_seed
from app.db.seed.schemas import SeedData
from app.models import Category, Merchant
from tests.integration.test_recommendation_service import id_of

pytestmark = pytest.mark.integration

# Names no real seed uses; each list is filtered to them, since the test database may also
# hold other rows.
PREFIX = "Catalog Test"


async def load(session: AsyncSession) -> None:
    data = {
        "banks": [
            {"name": f"{PREFIX} Bank B", "cards": [f"{PREFIX} Gold"]},
            {"name": f"{PREFIX} Bank A", "cards": [f"{PREFIX} Platinum", f"{PREFIX} Gold"]},
        ],
        "categories": [
            {"name": f"{PREFIX} Groceries", "merchants": [f"{PREFIX} Market"]},
            {"name": f"{PREFIX} Fuel", "merchants": []},
        ],
        "campaigns": [],
    }
    await apply_seed(session, SeedData.model_validate(data))


async def ours(api: AsyncClient, path: str) -> list[dict[str, Any]]:
    response = await api.get(f"/api/v1/{path}")
    assert response.status_code == 200
    return [item for item in response.json() if item["name"].startswith(PREFIX)]


async def test_categories_are_listed_by_name(api: AsyncClient, session: AsyncSession) -> None:
    await load(session)

    assert await ours(api, "categories") == [
        {"id": await id_of(session, Category, f"{PREFIX} Fuel"), "name": f"{PREFIX} Fuel"},
        {
            "id": await id_of(session, Category, f"{PREFIX} Groceries"),
            "name": f"{PREFIX} Groceries",
        },
    ]


async def test_merchants_carry_their_category(api: AsyncClient, session: AsyncSession) -> None:
    await load(session)

    assert await ours(api, "merchants") == [
        {
            "id": await id_of(session, Merchant, f"{PREFIX} Market"),
            "name": f"{PREFIX} Market",
            "category_id": await id_of(session, Category, f"{PREFIX} Groceries"),
        }
    ]


async def test_cards_are_listed_by_bank_then_name(api: AsyncClient, session: AsyncSession) -> None:
    await load(session)

    listed = await ours(api, "cards")

    # Two banks have a "Gold": the bank tells them apart.
    assert [(card["bank"], card["name"]) for card in listed] == [
        (f"{PREFIX} Bank A", f"{PREFIX} Gold"),
        (f"{PREFIX} Bank A", f"{PREFIX} Platinum"),
        (f"{PREFIX} Bank B", f"{PREFIX} Gold"),
    ]
    assert set(listed[0]) == {"id", "name", "bank"}
    assert len({card["id"] for card in listed}) == 3
    assert all(isinstance(card["id"], int) for card in listed)
