from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import create_app


async def test_liveness_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.fixture
async def app_without_db(test_settings: Settings) -> AsyncIterator[FastAPI]:
    # Port 1 on localhost refuses connections immediately: a deterministic "DB is down".
    settings = test_settings.model_copy(update={"db_host": "127.0.0.1", "db_port": 1})
    application = create_app(settings)
    yield application
    await application.state.engine.dispose()


async def test_readiness_returns_503_when_database_is_down(app_without_db: FastAPI) -> None:
    transport = ASGITransport(app=app_without_db)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unavailable"}


async def test_liveness_does_not_depend_on_database(app_without_db: FastAPI) -> None:
    transport = ASGITransport(app=app_without_db)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")

    assert response.status_code == 200
