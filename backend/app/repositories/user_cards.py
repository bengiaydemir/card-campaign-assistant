"""Database access for the cards each user carries.

Every query here takes the user's id and filters on it: there is no way to read or change
another user's rows through this module (IDOR). The id always comes from the access token,
never from the request.
"""

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Bank, Card, User, UserCard
from app.schemas.catalog import CardItem


async def cards_of(session: AsyncSession, user_id: int) -> list[CardItem]:
    rows = await session.execute(
        select(Card.id, Card.name, Bank.name)
        .join(UserCard, UserCard.card_id == Card.id)
        .join(Bank, Bank.id == Card.bank_id)
        .where(UserCard.user_id == user_id)
        .order_by(Bank.name, Card.name)
    )
    return [CardItem(id=id_, name=name, bank=bank) for id_, name, bank in rows]


async def card_ids_of(session: AsyncSession, user_id: int) -> list[int]:
    return list(await session.scalars(select(UserCard.card_id).where(UserCard.user_id == user_id)))


async def lock_wallet(session: AsyncSession, user_id: int) -> None:
    """Hold the user's row until the transaction ends, so two concurrent additions cannot
    both see room under the card limit."""
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())


async def card_exists(session: AsyncSession, card_id: int) -> bool:
    return await session.scalar(select(Card.id).where(Card.id == card_id)) is not None


async def has_card(session: AsyncSession, user_id: int, card_id: int) -> bool:
    return await session.get(UserCard, (user_id, card_id)) is not None


async def count_cards(session: AsyncSession, user_id: int) -> int:
    count = await session.scalar(
        select(func.count()).select_from(UserCard).where(UserCard.user_id == user_id)
    )
    return count or 0


async def add_card(session: AsyncSession, user_id: int, card_id: int) -> None:
    session.add(UserCard(user_id=user_id, card_id=card_id))
    await session.flush()


async def remove_card(session: AsyncSession, user_id: int, card_id: int) -> bool:
    """Whether a row was deleted."""
    result = await session.execute(
        delete(UserCard)
        .where(UserCard.user_id == user_id, UserCard.card_id == card_id)
        .returning(UserCard.card_id)
    )
    return result.first() is not None
