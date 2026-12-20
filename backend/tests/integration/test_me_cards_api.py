import pytest
from httpx import AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.tokens import create_access_token
from app.db.seed.loader import apply_seed
from app.db.seed.schemas import SeedData
from app.models import Card, User, UserCard
from app.services.user_cards import MAX_CARDS
from tests.integration.test_recommendation_service import id_of, user_carrying

pytestmark = pytest.mark.integration

URL = "/api/v1/me/cards"
BANK = "Wallet Test Bank"
# One more card than a wallet may hold.
CARDS = [f"Wallet Card {n:02}" for n in range(MAX_CARDS + 1)]
GOLD, PLATINUM = CARDS[0], CARDS[1]
# The largest id a client may send: no test or seed creates that many cards.
NO_SUCH_CARD = 2_147_483_647


@pytest.fixture(autouse=True)
async def catalog(session: AsyncSession) -> None:
    data = {"banks": [{"name": BANK, "cards": CARDS}], "categories": [], "campaigns": []}
    await apply_seed(session, SeedData.model_validate(data))


async def token_for(session: AsyncSession, settings: Settings, username: str) -> dict[str, str]:
    user = await user_carrying(session, username)
    return {"Authorization": f"Bearer {create_access_token(user.id, settings)}"}


@pytest.fixture
async def ayse(session: AsyncSession, test_settings: Settings) -> dict[str, str]:
    return await token_for(session, test_settings, "ayse_1")


@pytest.fixture
async def mehmet(session: AsyncSession, test_settings: Settings) -> dict[str, str]:
    return await token_for(session, test_settings, "mehmet_2")


async def card_url(session: AsyncSession, name: str) -> str:
    return f"{URL}/{await id_of(session, Card, name)}"


async def names_in_wallet(api: AsyncClient, headers: dict[str, str]) -> list[str]:
    response = await api.get(URL, headers=headers)
    assert response.status_code == 200
    return [card["name"] for card in response.json()]


async def test_new_wallet_is_empty(api: AsyncClient, ayse: dict[str, str]) -> None:
    assert await names_in_wallet(api, ayse) == []


async def test_added_card_is_listed_with_its_bank(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    response = await api.put(await card_url(session, GOLD), headers=ayse)

    assert response.status_code == 204
    listed = (await api.get(URL, headers=ayse)).json()
    assert listed == [{"id": await id_of(session, Card, GOLD), "name": GOLD, "bank": BANK}]


async def test_adding_a_card_twice_keeps_one(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    await api.put(await card_url(session, GOLD), headers=ayse)

    response = await api.put(await card_url(session, GOLD), headers=ayse)

    assert response.status_code == 204
    assert await names_in_wallet(api, ayse) == [GOLD]


async def test_removed_card_is_gone(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    await api.put(await card_url(session, GOLD), headers=ayse)
    await api.put(await card_url(session, PLATINUM), headers=ayse)

    response = await api.delete(await card_url(session, GOLD), headers=ayse)

    assert response.status_code == 204
    assert await names_in_wallet(api, ayse) == [PLATINUM]


async def test_removing_a_card_not_carried_is_not_an_error(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    response = await api.delete(await card_url(session, GOLD), headers=ayse)

    assert response.status_code == 204


async def test_unknown_card_cannot_be_added(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    response = await api.put(f"{URL}/{NO_SUCH_CARD}", headers=ayse)

    assert response.status_code == 404
    assert response.json() == {"detail": "unknown card"}
    assert await names_in_wallet(api, ayse) == []


@pytest.mark.parametrize("card_id", ["0", "-1", str(2**31), "gold"])
@pytest.mark.parametrize("method", ["PUT", "DELETE"])
async def test_card_id_outside_int4_is_a_validation_error(
    api: AsyncClient, ayse: dict[str, str], method: str, card_id: str
) -> None:
    # Refused before any query: a number past int4 would otherwise fail in the driver (500).
    response = await api.request(method, f"{URL}/{card_id}", headers=ayse)

    assert response.status_code == 422


async def test_wallet_has_a_limit(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str]
) -> None:
    for name in CARDS[:MAX_CARDS]:
        assert (await api.put(await card_url(session, name), headers=ayse)).status_code == 204

    response = await api.put(await card_url(session, CARDS[MAX_CARDS]), headers=ayse)

    assert response.status_code == 409
    assert response.json() == {"detail": f"a wallet holds at most {MAX_CARDS} cards"}
    # A full wallet still accepts a card it already holds: nothing would change.
    assert (await api.put(await card_url(session, GOLD), headers=ayse)).status_code == 204
    assert len(await names_in_wallet(api, ayse)) == MAX_CARDS


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", ""), ("PUT", "/1"), ("DELETE", "/1")],
)
async def test_wallet_needs_a_signed_in_user(api: AsyncClient, method: str, path: str) -> None:
    response = await api.request(method, f"{URL}{path}")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


# ---------------------------------------------------------------- one user, one wallet (IDOR)


async def test_users_see_only_their_own_cards(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str], mehmet: dict[str, str]
) -> None:
    await api.put(await card_url(session, GOLD), headers=ayse)
    await api.put(await card_url(session, PLATINUM), headers=mehmet)

    assert await names_in_wallet(api, ayse) == [GOLD]
    assert await names_in_wallet(api, mehmet) == [PLATINUM]


async def test_removing_a_card_touches_only_the_callers_wallet(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str], mehmet: dict[str, str]
) -> None:
    await api.put(await card_url(session, GOLD), headers=ayse)

    # Mehmet knows the card id (the catalog is public), but the path has no user in it:
    # the delete can only ever reach his own wallet.
    response = await api.delete(await card_url(session, GOLD), headers=mehmet)

    assert response.status_code == 204
    assert await names_in_wallet(api, ayse) == [GOLD]


async def test_one_users_full_wallet_does_not_limit_another(
    api: AsyncClient, session: AsyncSession, ayse: dict[str, str], mehmet: dict[str, str]
) -> None:
    for name in CARDS[:MAX_CARDS]:
        await api.put(await card_url(session, name), headers=ayse)

    response = await api.put(await card_url(session, CARDS[MAX_CARDS]), headers=mehmet)

    assert response.status_code == 204


# ---------------------------------------------------------------- database constraints


async def test_deleting_an_account_empties_its_wallet(session: AsyncSession) -> None:
    user = await user_carrying(session, "leaving", GOLD, PLATINUM)

    await session.execute(delete(User).where(User.id == user.id))

    remaining = await session.scalar(
        select(func.count()).select_from(UserCard).where(UserCard.user_id == user.id)
    )
    assert remaining == 0


async def test_a_carried_card_cannot_leave_the_catalog(session: AsyncSession) -> None:
    await user_carrying(session, "holder", GOLD)

    with pytest.raises(IntegrityError, match="fk_user_cards_card_id_cards"):
        await session.execute(delete(Card).where(Card.name == GOLD))


async def test_database_refuses_the_same_card_twice(session: AsyncSession) -> None:
    user = await user_carrying(session, "twice", GOLD)

    session.add(UserCard(user_id=user.id, card_id=await id_of(session, Card, GOLD)))
    with pytest.raises(IntegrityError, match="pk_user_cards"):
        await session.flush()
