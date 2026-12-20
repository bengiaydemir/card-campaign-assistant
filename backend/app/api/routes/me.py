"""The signed-in user's own data.

No user id appears in these paths: the user is always the one the access token names, so
no request can reach another user's rows by changing a number (IDOR).
"""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status

from app.api.deps import CurrentUserDep, SessionDep
from app.repositories import user_cards
from app.schemas.catalog import CardItem
from app.services import user_cards as wallet

router = APIRouter(prefix="/me", tags=["me"])

# A PostgreSQL integer (int4): a larger number would fail inside the driver as a 500.
CardId = Annotated[int, Path(gt=0, le=2_147_483_647)]


@router.get("/cards")
async def list_my_cards(user: CurrentUserDep, session: SessionDep) -> list[CardItem]:
    """The cards the user carries, sorted by bank and name."""
    return await user_cards.cards_of(session, user.id)


@router.put("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def add_my_card(card_id: CardId, user: CurrentUserDep, session: SessionDep) -> None:
    """Add a catalog card to the user's wallet. Idempotent: adding it twice is not an error."""
    try:
        await wallet.add_card(session, user.id, card_id)
    except wallet.UnknownCardError:
        # The catalog is public (GET /cards), so this reveals nothing.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown card") from None
    except wallet.TooManyCardsError:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"a wallet holds at most {wallet.MAX_CARDS} cards"
        ) from None


@router.delete("/cards/{card_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_my_card(card_id: CardId, user: CurrentUserDep, session: SessionDep) -> None:
    """Remove a card from the user's wallet. Idempotent: a card not there is not an error."""
    await wallet.remove_card(session, user.id, card_id)
