"""Provision the database roles and databases (least privilege). Idempotent.

Run with ``python -m app.db.provision``. It is the only code that uses the admin
(superuser) credentials, and the single place the privilege model is defined, for every
environment: the ``db-init`` job in Docker Compose, CI, and local runs without Docker.

Privilege model, per database:

* The **migrator** role owns the database and the ``public`` schema: it can run DDL.
* The **app** role can connect and use the schema, and gets SELECT/INSERT/UPDATE/DELETE on
  tables the migrator creates (default privileges). It cannot create, alter or drop
  objects, is not a superuser, and has statement timeouts against runaway queries.
* The **reader** role, only when ``DB_READER_PASSWORD`` is set, can connect and SELECT from
  the catalog and campaign tables in ``READER_TABLES``, nothing else: not the users, not
  their wallets, not a table added later. Its sessions are read-only by default as well.
  The Java service in ``backend-java`` uses it.
* ``PUBLIC`` (every other role) gets nothing: no CONNECT, no schema access.

Re-running is safe and re-syncs passwords and grants with the current settings, so
rotating a password is: change ``.env``, run this again.
"""

import asyncio
import getpass
import logging
import sys
from dataclasses import dataclass

import asyncpg

from app.core.config import MissingCredentialsError, Settings, get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)

# Applied to the app role's sessions: a slow or malicious query cannot hold the database.
APP_ROLE_SETTINGS = {
    "statement_timeout": "15s",
    "idle_in_transaction_session_timeout": "60s",
}
# The reader's sessions are read-only as well: a second line behind its SELECT-only grants.
READER_ROLE_SETTINGS = {**APP_ROLE_SETTINGS, "default_transaction_read_only": "on"}

# What the reader may SELECT: an allowlist, not "all tables". users and user_cards stay out
# (password hashes, who carries which card), and a table added later stays out until it is
# listed here on purpose.
READER_TABLES = (
    "banks",
    "cards",
    "categories",
    "merchants",
    "campaigns",
    "campaign_cards",
    "campaign_tiers",
)


def reader_grants(reader: str, existing_tables: set[str]) -> list[str]:
    """GRANT statements for the reader's tables that exist. Shared with alembic/env.py:
    provisioning runs before the first migration, when the tables do not exist yet, so the
    migration job grants them again right after creating them."""
    reader_q = quote_ident(reader)
    return [
        f"GRANT SELECT ON {quote_ident(table)} TO {reader_q}"
        for table in READER_TABLES
        if table in existing_tables
    ]


def quote_ident(name: str) -> str:
    """Quote an SQL identifier. DDL cannot take bind parameters, so names are quoted."""
    return '"' + name.replace('"', '""') + '"'


def quote_literal(value: str) -> str:
    """Quote an SQL string literal (standard_conforming_strings is on by default)."""
    return "'" + value.replace("'", "''") + "'"


@dataclass(frozen=True)
class Role:
    name: str
    password: str


async def ensure_role(conn: asyncpg.Connection, role: Role) -> None:
    exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role.name)
    verb = "ALTER" if exists else "CREATE"
    # Attributes are stated explicitly, so a role that was granted more by hand is reset.
    await conn.execute(
        f"{verb} ROLE {quote_ident(role.name)} WITH LOGIN NOSUPERUSER NOCREATEDB "
        f"NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {quote_literal(role.password)}"
    )
    logger.info("Role %s %s", role.name, "updated" if exists else "created")


async def ensure_database(conn: asyncpg.Connection, name: str, owner: str) -> None:
    db, owner_q = quote_ident(name), quote_ident(owner)
    if await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", name):
        await conn.execute(f"ALTER DATABASE {db} OWNER TO {owner_q}")
        logger.info("Database %s exists, owner %s", name, owner)
    else:
        await conn.execute(f"CREATE DATABASE {db} OWNER {owner_q}")
        logger.info("Database %s created, owner %s", name, owner)


async def apply_grants(
    conn: asyncpg.Connection, db: str, migrator: str, app: str, reader: str | None = None
) -> None:
    """Run while connected to ``db`` (schema-level grants are per database)."""
    db_q, mig, app_q = quote_ident(db), quote_ident(migrator), quote_ident(app)
    statements = [
        f"REVOKE ALL ON DATABASE {db_q} FROM PUBLIC",
        f"GRANT CONNECT ON DATABASE {db_q} TO {app_q}",
        f"ALTER SCHEMA public OWNER TO {mig}",
        "REVOKE ALL ON SCHEMA public FROM PUBLIC",
        f"GRANT USAGE ON SCHEMA public TO {app_q}",
        # Objects the migrator creates later: DML for the app, nothing more.
        f"ALTER DEFAULT PRIVILEGES FOR ROLE {mig} IN SCHEMA public "
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {app_q}",
        f"ALTER DEFAULT PRIVILEGES FOR ROLE {mig} IN SCHEMA public "
        f"GRANT USAGE, SELECT ON SEQUENCES TO {app_q}",
        # Objects that already exist (re-run after migrations).
        f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {app_q}",
        f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {app_q}",
    ]
    if reader is not None:
        reader_q = quote_ident(reader)
        statements += [
            f"GRANT CONNECT ON DATABASE {db_q} TO {reader_q}",
            f"GRANT USAGE ON SCHEMA public TO {reader_q}",
            # Reset first, so a grant made by hand (or by an older version) does not survive.
            f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {reader_q}",
            f"ALTER DEFAULT PRIVILEGES FOR ROLE {mig} IN SCHEMA public "
            f"REVOKE ALL ON TABLES FROM {reader_q}",
        ]
    async with conn.transaction():
        for statement in statements:
            await conn.execute(statement)
        # The app has no business changing which migration the schema is at.
        if await conn.fetchval("SELECT to_regclass('public.alembic_version') IS NOT NULL"):
            await conn.execute(f"REVOKE ALL ON public.alembic_version FROM {app_q}")
        if reader is not None:
            rows = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            for statement in reader_grants(reader, {row["tablename"] for row in rows}):
                await conn.execute(statement)


def default_databases(settings: Settings) -> list[str]:
    # The test database exists everywhere except production.
    if settings.is_production:
        return [settings.db_name]
    return [settings.db_name, settings.test_db_name]


async def provision(
    settings: Settings, admin_password: str, databases: list[str] | None = None
) -> None:
    if settings.db_migrator_password is None:
        raise MissingCredentialsError("DB_MIGRATOR_PASSWORD is required for provisioning")
    migrator = Role(settings.db_migrator_user, settings.db_migrator_password.get_secret_value())
    app = Role(settings.db_app_user, settings.db_app_password.get_secret_value())
    reader = (
        Role(settings.db_reader_user, settings.db_reader_password.get_secret_value())
        if settings.db_reader_password is not None
        else None
    )
    if databases is None:
        databases = default_databases(settings)

    async def connect(database: str) -> asyncpg.Connection:
        return await asyncpg.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_admin_user,
            password=admin_password,
            database=database,
            timeout=settings.db_connect_timeout_seconds,
        )

    conn = await connect("postgres")  # maintenance database, always present
    try:
        for role in (migrator, app) if reader is None else (migrator, app, reader):
            await ensure_role(conn, role)
        app_role = quote_ident(app.name)
        for name, value in APP_ROLE_SETTINGS.items():
            await conn.execute(f"ALTER ROLE {app_role} SET {name} = {quote_literal(value)}")
        if reader is not None:
            reader_role = quote_ident(reader.name)
            for name, value in READER_ROLE_SETTINGS.items():
                await conn.execute(f"ALTER ROLE {reader_role} SET {name} = {quote_literal(value)}")
        for db in databases:
            await ensure_database(conn, db, owner=migrator.name)
    finally:
        await conn.close()

    for db in databases:
        conn = await connect(db)
        try:
            await apply_grants(
                conn,
                db,
                migrator=migrator.name,
                app=app.name,
                reader=None if reader is None else reader.name,
            )
            logger.info("Grants applied on %s", db)
        finally:
            await conn.close()


def _admin_password(settings: Settings) -> str:
    if settings.db_admin_password is not None:
        return settings.db_admin_password.get_secret_value()
    if sys.stdin.isatty():
        # Local runs can keep the superuser password out of .env entirely.
        return getpass.getpass(f"Password for PostgreSQL admin role '{settings.db_admin_user}': ")
    raise MissingCredentialsError("DB_ADMIN_PASSWORD is required for provisioning")


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(provision(settings, _admin_password(settings)))


if __name__ == "__main__":
    main()
