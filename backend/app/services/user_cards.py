"""The user's wallet: which catalog cards they carry."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import user_cards

# More cards than anyone carries, but small enough that the engine's campaigns x cards loop
# stays cheap on every recommendation.
MAX_CARDS = 20


class UnknownCardError(LookupError):
    """The card is not in the catalog."""


class TooManyCardsError(Exception):
    """The user already carries MAX_CARDS cards."""


async def add_card(session: AsyncSession, user_id: int, card_id: int) -> bool:
    """Add a card to the user's wallet. False if it was already there (nothing changes)."""
    await user_cards.lock_wallet(session, user_id)
    if not await user_cards.card_exists(session, card_id):
        raise UnknownCardError(card_id)
    if await user_cards.has_card(session, user_id, card_id):
        return False
    if await user_cards.count_cards(session, user_id) >= MAX_CARDS:
        raise TooManyCardsError
    await user_cards.add_card(session, user_id, card_id)
    await session.commit()
    return True


async def remove_card(session: AsyncSession, user_id: int, card_id: int) -> bool:
    """Remove a card from the user's wallet. False if it was not there (nothing changes)."""
    removed = await user_cards.remove_card(session, user_id, card_id)
    await session.commit()
    return removed
