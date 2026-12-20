from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Settings for tests. Always points at a separate ``<db>_test`` database,
    so running the suite can never touch development data."""
    try:
        # Same sources as the app: env vars (Docker, CI) first, then the repo's .env (local).
        base = Settings()
    except ValidationError:
        # Fresh clone without a .env: unit tests must still run; only DB tests need a password.
        base = Settings(db_app_password=SecretStr("postgres"))
    return base.model_copy(
        update={
            "environment": "test",
            "db_name": base.test_db_name,
            # Tokens minted in tests never need the real key.
            "jwt_secret": SecretStr("test-jwt-secret-of-at-least-32-bytes"),
            # Tests never call a real model, whatever the developer's .env says.
            "llm_provider": "mock",
        }
    )


@pytest.fixture
async def app(test_settings: Settings) -> AsyncIterator[FastAPI]:
    application = create_app(test_settings)
    yield application
    await application.state.engine.dispose()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
