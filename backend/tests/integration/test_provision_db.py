"""Provisioning against the real server. Needs the admin and migrator credentials, which
only the test runner gets (CI job, `docker compose run --rm test`), never the API container."""

import asyncpg
import pytest

from app.core.config import Settings
from app.db.provision import provision

pytestmark = pytest.mark.integration


@pytest.fixture
def admin_password(test_settings: Settings) -> str:
    if test_settings.db_admin_password is None or test_settings.db_migrator_password is None:
        pytest.skip("admin/migrator credentials are not available to this process")
    return test_settings.db_admin_password.get_secret_value()


async def test_provisioning_is_idempotent(test_settings: Settings, admin_password: str) -> None:
    # Only the test database is touched; development data is never part of the test run.
    for _ in range(2):
        await provision(test_settings, admin_password, databases=[test_settings.db_name])

    conn = await asyncpg.connect(
        host=test_settings.db_host,
        port=test_settings.db_port,
        user=test_settings.db_admin_user,
        password=admin_password,
        database=test_settings.db_name,
    )
    try:
        owner = await conn.fetchval(
            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = $1",
            test_settings.db_name,
        )
        public_can_connect = await conn.fetchval(
            "SELECT has_database_privilege('public', $1, 'CONNECT')", test_settings.db_name
        )
    finally:
        await conn.close()

    assert owner == test_settings.db_migrator_user
    assert public_can_connect is False
