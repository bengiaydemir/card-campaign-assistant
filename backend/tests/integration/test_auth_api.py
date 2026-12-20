import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.repositories.users import create_user

pytestmark = pytest.mark.integration

URL = "/api/v1/auth/register"
PASSPHRASE = "correct horse battery"
# A valid Argon2id PHC string, for inserts that bypass the API.
SOME_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2hoYXNoaGFzaA"


async def stored_users(session: AsyncSession) -> list[User]:
    return list(await session.scalars(select(User).order_by(User.id)))


async def test_registration_stores_a_hash_not_the_password(
    api: AsyncClient, session: AsyncSession
) -> None:
    response = await api.post(URL, json={"username": "Ayse_1", "password": PASSPHRASE})

    assert response.status_code == 201
    # Only the username comes back: never the hash.
    assert response.json() == {"username": "ayse_1"}
    (user,) = await stored_users(session)
    assert user.username == "ayse_1"
    assert user.password_hash.startswith("$argon2id$")
    assert PASSPHRASE not in user.password_hash


async def test_username_is_taken_whatever_the_case(api: AsyncClient, session: AsyncSession) -> None:
    await api.post(URL, json={"username": "ayse_1", "password": PASSPHRASE})

    response = await api.post(URL, json={"username": "AYSE_1", "password": "another passphrase"})

    assert response.status_code == 409
    assert response.json() == {"detail": "username is taken"}
    assert len(await stored_users(session)) == 1


async def test_refused_registration_stores_nothing(api: AsyncClient, session: AsyncSession) -> None:
    response = await api.post(URL, json={"username": "ayse_1", "password": "short"})

    assert response.status_code == 422
    assert await session.scalar(select(func.count()).select_from(User)) == 0


# ---------------------------------------------------------------- database constraints


@pytest.mark.parametrize(
    ("username", "password_hash", "constraint"),
    [
        pytest.param("Ayse", SOME_HASH, "ck_users_username_format", id="upper-case"),
        pytest.param("ab", SOME_HASH, "ck_users_username_format", id="too-short"),
        pytest.param("ay\u015fe", SOME_HASH, "ck_users_username_format", id="non-ascii"),
        pytest.param("ayse", PASSPHRASE, "ck_users_password_hash_argon2id", id="plain-password"),
        pytest.param(
            "ayse",
            "$2b$12$abcdefghijklmnopqrstuv",
            "ck_users_password_hash_argon2id",
            id="bcrypt-hash",
        ),
    ],
)
async def test_database_rejects_invalid_user(
    session: AsyncSession, username: str, password_hash: str, constraint: str
) -> None:
    session.add(User(username=username, password_hash=password_hash))

    with pytest.raises(IntegrityError, match=constraint):
        await session.flush()


async def test_database_rejects_duplicate_username(session: AsyncSession) -> None:
    session.add(User(username="ayse", password_hash=SOME_HASH))
    await session.flush()

    session.add(User(username="ayse", password_hash=SOME_HASH))
    with pytest.raises(IntegrityError, match="uq_users_username"):
        await session.flush()


async def test_other_database_errors_are_not_reported_as_taken(session: AsyncSession) -> None:
    # A bug that passed the plain password instead of its hash: the database refuses it,
    # and the error surfaces as it is, not as "username is taken".
    with pytest.raises(IntegrityError, match="ck_users_password_hash_argon2id"):
        await create_user(session, "ayse", PASSPHRASE)
