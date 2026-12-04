from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.core.security_headers import API_HEADERS
from app.main import create_app


async def test_api_responses_carry_security_headers(client: AsyncClient) -> None:
    response = await client.get("/health")

    for name, value in API_HEADERS.items():
        assert response.headers[name] == value
    assert "strict-transport-security" not in response.headers  # HTTP in development


async def test_error_responses_carry_security_headers(client: AsyncClient) -> None:
    response = await client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"


async def test_docs_skip_only_the_strict_csp(client: AsyncClient) -> None:
    response = await client.get("/docs")

    assert response.status_code == 200
    assert "content-security-policy" not in response.headers  # Swagger UI loads from a CDN
    assert response.headers["X-Frame-Options"] == "DENY"


async def test_server_header_is_not_set_by_the_app(client: AsyncClient) -> None:
    # uvicorn adds its own Server header unless started with --no-server-header (Dockerfile).
    response = await client.get("/health")

    assert "server" not in response.headers


async def test_hsts_is_sent_in_production(test_settings: Settings) -> None:
    app: FastAPI = create_app(test_settings.model_copy(update={"environment": "production"}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/health")

    assert response.headers["Strict-Transport-Security"].startswith("max-age=63072000")
    await app.state.engine.dispose()
