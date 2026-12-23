"""Provisioning against the real server. Needs the admin and migrator credentials, which
only the test runner gets (CI job, `docker compose run --rm test`), never the API container."""

from collections.abc import AsyncIterator

import asyncpg
import pytest
from pydantic import SecretStr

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


# Obviously fake: a realistic-looking password would trip the secret scanner.
READER_PASSWORD = "r" * 24


@pytest.fixture
async def reader(test_settings: Settings, admin_password: str) -> AsyncIterator[asyncpg.Connection]:
    """A connection as the reader role, provisioned on the test database only."""
    settings = test_settings.model_copy(update={"db_reader_password": SecretStr(READER_PASSWORD)})
    await provision(settings, admin_password, databases=[settings.db_name])
    conn = await asyncpg.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_reader_user,
        password=READER_PASSWORD,
        database=settings.db_name,
    )
    try:
        yield conn
    finally:
        await conn.close()


async def test_reader_can_read_tables(reader: asyncpg.Connection) -> None:
    assert await reader.fetchval("SELECT count(*) FROM categories") >= 0


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO categories (name) VALUES ('should not exist')",
        "UPDATE categories SET name = name",
        "DELETE FROM categories",
        "CREATE TABLE should_not_exist (id int)",
        "SELECT * FROM alembic_version",
    ],
)
async def test_reader_cannot_write_change_the_schema_or_see_migrations(
    reader: asyncpg.Connection, statement: str
) -> None:
    # The session is read-only too, so a write may fail on either line of defence.
    with pytest.raises((asyncpg.InsufficientPrivilegeError, asyncpg.ReadOnlySQLTransactionError)):
        await reader.execute(statement)


async def test_reader_cannot_write_even_in_a_read_write_transaction(
    reader: asyncpg.Connection,
) -> None:
    # Any client can turn the read-only default off for its session; the grants still stop it.
    await reader.execute("SET default_transaction_read_only = off")

    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        await reader.execute("INSERT INTO categories (name) VALUES ('should not exist')")


async def test_reader_sessions_are_read_only_with_a_timeout(reader: asyncpg.Connection) -> None:
    assert await reader.fetchval("SHOW default_transaction_read_only") == "on"
    assert await reader.fetchval("SHOW statement_timeout") == "15s"
