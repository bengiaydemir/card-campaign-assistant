import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.integration


async def test_readiness_is_ok_with_real_database(client: AsyncClient) -> None:
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
