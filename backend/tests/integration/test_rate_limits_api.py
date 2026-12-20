import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimiter, RateLimits
from app.core.tokens import create_access_token
from app.models import Merchant
from tests.integration.test_recommendation_service import CARD, MARKET, id_of, load, user_carrying

pytestmark = pytest.mark.integration

PASSPHRASE = "correct horse battery"
LIMIT = 2


@pytest.fixture(autouse=True)
def small_limits(app: FastAPI) -> None:
    # Small limits keep the tests fast; the real numbers live in RateLimits.
    app.state.rate_limits = RateLimits(
        login=RateLimiter(LIMIT, 60),
        register=RateLimiter(LIMIT, 3600),
        recommendations=RateLimiter(LIMIT, 60),
    )


def assert_refused(status: int, headers: dict[str, str], wait_at_most: int) -> None:
    assert status == 429
    assert 0 < int(headers["retry-after"]) <= wait_at_most


async def login(api: AsyncClient, password: str = PASSPHRASE) -> int:
    response = await api.post(
        "/api/v1/auth/login", json={"username": "ayse_1", "password": password}
    )
    return response.status_code


async def test_login_is_limited_per_client(api: AsyncClient) -> None:
    await api.post("/api/v1/auth/register", json={"username": "ayse_1", "password": PASSPHRASE})
    for _ in range(LIMIT):
        assert await login(api, "a wrong passphrase") == 401

    # Even the right password: the limit is on attempts, not on failures.
    response = await api.post(
        "/api/v1/auth/login", json={"username": "ayse_1", "password": PASSPHRASE}
    )

    assert_refused(response.status_code, dict(response.headers), 60)
    assert response.json() == {"detail": "too many requests"}


async def test_refused_login_never_reaches_the_password_hasher(
    api: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    for _ in range(LIMIT):
        await login(api)

    async def must_not_run(*_: object) -> bool:
        raise AssertionError("Argon2 ran for a refused request")

    monkeypatch.setattr("app.services.auth.verify_password", must_not_run)

    assert await login(api) == 429


async def test_another_client_is_not_limited(app: FastAPI, api: AsyncClient) -> None:
    for _ in range(LIMIT + 1):
        await login(api)

    transport = ASGITransport(app=app, client=("198.51.100.20", 4000))
    async with AsyncClient(transport=transport, base_url="http://test") as other:
        assert await login(other) == 401


async def test_registration_is_limited_per_client(api: AsyncClient) -> None:
    for n in range(LIMIT):
        response = await api.post(
            "/api/v1/auth/register", json={"username": f"user_{n}", "password": PASSPHRASE}
        )
        assert response.status_code == 201

    response = await api.post(
        "/api/v1/auth/register", json={"username": "one_more", "password": PASSPHRASE}
    )

    assert_refused(response.status_code, dict(response.headers), 3600)


async def test_recommendations_are_limited_per_user(
    api: AsyncClient, session: AsyncSession, test_settings: Settings
) -> None:
    await load(session)
    body = {
        "amount": "1200",
        "on": "2026-12-15",
        "channel": "in_store",
        "merchant_id": await id_of(session, Merchant, MARKET),
    }

    tokens = {
        name: create_access_token((await user_carrying(session, name, CARD)).id, test_settings)
        for name in ("ayse_1", "mehmet_2")
    }

    async def recommend(username: str) -> int:
        headers = {"Authorization": f"Bearer {tokens[username]}"}
        response = await api.post("/api/v1/recommendations", json=body, headers=headers)
        return response.status_code

    assert [await recommend("ayse_1") for _ in range(LIMIT)] == [200] * LIMIT
    assert await recommend("ayse_1") == 429
    # Same address, another account: counted apart.
    assert await recommend("mehmet_2") == 200


async def test_anonymous_recommendations_are_refused_before_counting(
    api: AsyncClient, session: AsyncSession
) -> None:
    for _ in range(LIMIT + 1):
        response = await api.post("/api/v1/recommendations", json={})
        assert response.status_code == 401
