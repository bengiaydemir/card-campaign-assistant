"""Read-only lists of the ids a recommendation request refers to.

Plain reads with no rules of their own, so the routes call the repository directly: a
service layer here would only pass the call through.
"""

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.repositories import catalog
from app.schemas.catalog import CardItem, CategoryItem, MerchantItem

router = APIRouter(tags=["catalog"])


@router.get("/categories")
async def list_categories(session: SessionDep) -> list[CategoryItem]:
    return await catalog.categories(session)


@router.get("/merchants")
async def list_merchants(session: SessionDep) -> list[MerchantItem]:
    return await catalog.merchants(session)


@router.get("/cards")
async def list_cards(session: SessionDep) -> list[CardItem]:
    return await catalog.cards(session)
