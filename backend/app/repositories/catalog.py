"""Read the lists a client picks ids from.

No paging: the rows come from our own seed files, a few dozen at most, never from users.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bank, Card, Category, Merchant
from app.schemas.catalog import CardItem, CategoryItem, MerchantItem


async def categories(session: AsyncSession) -> list[CategoryItem]:
    rows = await session.execute(select(Category.id, Category.name).order_by(Category.name))
    return [CategoryItem(id=id_, name=name) for id_, name in rows]


async def merchants(session: AsyncSession) -> list[MerchantItem]:
    rows = await session.execute(
        select(Merchant.id, Merchant.name, Merchant.category_id).order_by(Merchant.name)
    )
    return [
        MerchantItem(id=id_, name=name, category_id=category_id) for id_, name, category_id in rows
    ]


async def cards(session: AsyncSession) -> list[CardItem]:
    # Card names are unique only within a bank ("Gold"), so the bank comes first.
    rows = await session.execute(
        select(Card.id, Card.name, Bank.name)
        .join(Bank, Bank.id == Card.bank_id)
        .order_by(Bank.name, Card.name)
    )
    return [CardItem(id=id_, name=name, bank=bank) for id_, name, bank in rows]
