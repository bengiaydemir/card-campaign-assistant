"""The app role's privileges, verified against the real database.

These tests are the executable form of the least-privilege model in app/db/provision.py:
if a grant is ever widened by mistake, CI fails.
"""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

pytestmark = pytest.mark.integration


@pytest.fixture
async def conn(app: FastAPI) -> AsyncIterator[AsyncConnection]:
    # The same engine (and therefore the same role) the API uses.
    async with app.state.engine.connect() as connection:
        yield connection


async def test_app_role_is_not_privileged(conn: AsyncConnection) -> None:
    row = (
        await conn.execute(
            text(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolbypassrls "
                "FROM pg_roles WHERE rolname = current_user"
            )
        )
    ).one()

    assert tuple(row) == (False, False, False, False)


@pytest.mark.parametrize(
    "ddl",
    [
        "CREATE TABLE should_not_exist (id int)",
        "CREATE SCHEMA should_not_exist",
        "CREATE ROLE should_not_exist",
        "CREATE DATABASE should_not_exist",
    ],
)
async def test_app_role_cannot_run_ddl(conn: AsyncConnection, ddl: str) -> None:
    # CREATE DATABASE cannot run inside a transaction block, so autocommit keeps the
    # failure about privileges, not about transactions.
    autocommit = await conn.execution_options(isolation_level="AUTOCOMMIT")
    with pytest.raises(DBAPIError, match=r"permission denied|must be|not have permission"):
        await autocommit.execute(text(ddl))


async def test_app_role_cannot_run_os_commands(conn: AsyncConnection) -> None:
    # COPY ... PROGRAM is the classic SQL-injection-to-RCE path on a superuser connection.
    with pytest.raises(DBAPIError, match=r"permission denied|must be superuser|privileges"):
        await conn.execute(text("COPY (SELECT 1) TO PROGRAM 'id'"))


async def test_app_role_has_statement_timeout(conn: AsyncConnection) -> None:
    timeout = (await conn.execute(text("SHOW statement_timeout"))).scalar_one()

    assert timeout == "15s"


async def test_app_role_cannot_touch_migration_state(conn: AsyncConnection) -> None:
    exists = (
        await conn.execute(text("SELECT to_regclass('public.alembic_version') IS NOT NULL"))
    ).scalar_one()
    if not exists:
        pytest.skip("no migrations applied to the test database")

    with pytest.raises(DBAPIError, match="permission denied"):
        await conn.execute(text("SELECT * FROM alembic_version"))
