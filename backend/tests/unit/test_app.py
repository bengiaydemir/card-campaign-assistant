import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import MissingCredentialsError, Settings
from app.main import create_app


async def test_unhandled_errors_do_not_leak_details(app: FastAPI, client: AsyncClient) -> None:
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    app.add_api_route("/boom", boom)

    response = await client.get("/boom")

    assert response.status_code == 500
    assert response.json() == {"detail": "Internal server error"}
    assert "secret" not in response.text


async def test_docs_are_disabled_in_production(test_settings: Settings) -> None:
    app = create_app(test_settings.model_copy(update={"environment": "production"}))

    assert app.docs_url is None
    assert app.openapi_url is None
    await app.state.engine.dispose()


async def test_cors_allows_only_configured_origins(test_settings: Settings) -> None:
    allowed = "http://localhost:3000"
    app = create_app(test_settings.model_copy(update={"cors_origins": [allowed]}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        ok = await client.get("/health", headers={"Origin": allowed})
        denied = await client.get("/health", headers={"Origin": "https://evil.example"})

    assert ok.headers.get("access-control-allow-origin") == allowed
    assert "access-control-allow-origin" not in denied.headers
    await app.state.engine.dispose()


async def test_cors_never_allows_credentials(test_settings: Settings) -> None:
    allowed = "http://localhost:3000"
    app = create_app(test_settings.model_copy(update={"cors_origins": [allowed]}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        preflight = await client.options(
            "/health",
            headers={"Origin": allowed, "Access-Control-Request-Method": "GET"},
        )

    assert preflight.headers.get("access-control-allow-origin") == allowed
    assert "access-control-allow-credentials" not in preflight.headers
    await app.state.engine.dispose()


def test_app_refuses_to_start_without_a_jwt_key(test_settings: Settings) -> None:
    settings = test_settings.model_copy(update={"jwt_secret": None})

    with pytest.raises(MissingCredentialsError, match="JWT_SECRET"):
        create_app(settings)
