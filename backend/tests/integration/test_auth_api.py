import pytest
from argon2 import PasswordHasher
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.passwords import needs_rehash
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


# ---------------------------------------------------------------- login and the current user

LOGIN_URL = "/api/v1/auth/login"
ME_URL = "/api/v1/auth/me"


async def register_and_login(api: AsyncClient, username: str = "ayse_1") -> str:
    await api.post(URL, json={"username": username, "password": PASSPHRASE})
    response = await api.post(LOGIN_URL, json={"username": username, "password": PASSPHRASE})
    assert response.status_code == 200
    token: str = response.json()["access_token"]
    return token


def bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_login_gives_a_token_for_the_account(
    api: AsyncClient, test_settings: Settings
) -> None:
    await api.post(URL, json={"username": "ayse_1", "password": PASSPHRASE})

    # The username is normalised the same way as at registration.
    response = await api.post(LOGIN_URL, json={"username": " Ayse_1", "password": PASSPHRASE})

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == test_settings.access_token_minutes * 60
    me = await api.get(ME_URL, headers=bearer(body["access_token"]))
    assert me.status_code == 200
    assert me.json() == {"username": "ayse_1"}


@pytest.mark.parametrize(
    ("username", "password"),
    [
        pytest.param("ayse_1", "a wrong passphrase", id="wrong-password"),
        pytest.param("nobody", PASSPHRASE, id="unknown-username"),
    ],
)
async def test_failed_logins_look_the_same(api: AsyncClient, username: str, password: str) -> None:
    await api.post(URL, json={"username": "ayse_1", "password": PASSPHRASE})

    response = await api.post(LOGIN_URL, json={"username": username, "password": password})

    # Nothing tells an unknown username apart from a wrong password.
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid username or password"}
    assert response.headers["www-authenticate"] == "Bearer"


async def test_login_upgrades_a_hash_made_with_older_parameters(
    api: AsyncClient, session: AsyncSession
) -> None:
    old_hash = PasswordHasher(time_cost=1, memory_cost=8 * 1024).hash(PASSPHRASE)
    await create_user(session, "ayse_1", old_hash)

    response = await api.post(LOGIN_URL, json={"username": "ayse_1", "password": PASSPHRASE})

    assert response.status_code == 200
    (user,) = await stored_users(session)
    assert user.password_hash != old_hash
    assert not needs_rehash(user.password_hash)
    assert PasswordHasher().verify(user.password_hash, PASSPHRASE)


async def test_me_needs_a_token(api: AsyncClient) -> None:
    response = await api.get(ME_URL)

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid or missing access token"}
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize(
    "authorization",
    [
        pytest.param("Bearer not-a-jwt", id="garbage"),
        pytest.param("Basic YXlzZTpwYXNz", id="other-scheme"),
        pytest.param("Bearer", id="empty"),
    ],
)
async def test_me_refuses_a_bad_authorization_header(api: AsyncClient, authorization: str) -> None:
    response = await api.get(ME_URL, headers={"Authorization": authorization})

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid or missing access token"}


async def test_token_of_a_deleted_account_stops_working(
    api: AsyncClient, session: AsyncSession
) -> None:
    token = await register_and_login(api)
    (user,) = await stored_users(session)
    await session.delete(user)
    await session.flush()

    # The token itself is still valid and unexpired: the database lookup refuses it.
    response = await api.get(ME_URL, headers=bearer(token))

    assert response.status_code == 401


async def test_token_names_only_its_own_account(api: AsyncClient) -> None:
    ayse = await register_and_login(api, "ayse_1")
    mehmet = await register_and_login(api, "mehmet_2")

    assert (await api.get(ME_URL, headers=bearer(ayse))).json() == {"username": "ayse_1"}
    assert (await api.get(ME_URL, headers=bearer(mehmet))).json() == {"username": "mehmet_2"}
