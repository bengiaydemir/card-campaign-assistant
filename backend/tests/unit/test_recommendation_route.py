from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.api.deps import get_current_user
from app.core.config import Settings
from app.main import create_app
from app.models import User


def signed_in_user() -> User:
    # Stands in for the token check, which would otherwise query the (missing) database.
    return User(id=1, username="ayse_1")


@pytest.fixture
async def app_without_db(test_settings: Settings) -> AsyncIterator[FastAPI]:
    # Port 1 on localhost refuses connections immediately: any query would fail with a 500.
    settings = test_settings.model_copy(update={"db_host": "127.0.0.1", "db_port": 1})
    application = create_app(settings)
    application.dependency_overrides[get_current_user] = signed_in_user
    yield application
    await application.state.engine.dispose()


async def test_invalid_body_never_reaches_the_database(app_without_db: FastAPI) -> None:
    transport = ASGITransport(app=app_without_db, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/recommendations",
            json={"amount": "-1", "channel": "any", "merchant_id": 1},
        )

    # A 422, not a 500: the body was refused before any query ran.
    assert response.status_code == 422
    assert {error["loc"][-1] for error in response.json()["detail"]} == {"amount", "channel"}


async def test_validation_error_does_not_echo_the_input(app_without_db: FastAPI) -> None:
    transport = ASGITransport(app=app_without_db, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/auth/register",
            json={"username": "ayse_1", "password": "short-secret"},
        )

    assert response.status_code == 422
    (error,) = response.json()["detail"]
    # Where and why, never the value: a rejected password must not travel back.
    assert error["loc"] == ["body", "password"]
    assert "input" not in error
    assert "short-secret" not in response.text
