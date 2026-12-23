import asyncio
from logging.config import fileConfig

from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from app import models  # noqa: F401  # registers all models on Base.metadata
from app.core.config import get_settings
from app.db.base import Base
from app.db.provision import quote_ident, reader_grants

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Generate SQL without a DB connection (``alembic upgrade head --sql``).

    Only the dialect matters here, so no credentials are needed.
    """
    context.configure(
        url="postgresql+asyncpg://",
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
        # Tables created by the migrator get DML for the app role via default privileges
        # (see app/db/provision.py); the migration bookkeeping table is the exception.
        settings = get_settings()
        app_role = quote_ident(settings.db_app_user)
        connection.execute(text(f"REVOKE ALL ON alembic_version FROM {app_role}"))
        # The optional reader gets SELECT on its allowlist only, and only tables the migrator
        # owns can be granted here: provisioning ran before these tables existed.
        reader = settings.db_reader_user
        if connection.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :name"), {"name": reader}
        ).scalar():
            tables = connection.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            ).scalars()
            for statement in reader_grants(reader, set(tables)):
                connection.execute(text(statement))


def target_database() -> str:
    """``alembic -x target=test upgrade head`` migrates the test database instead."""
    settings = get_settings()
    target = context.get_x_argument(as_dictionary=True).get("target", "main")
    if target not in {"main", "test"}:
        raise ValueError(f"Unknown migration target {target!r}; use main or test")
    return settings.test_db_name if target == "test" else settings.db_name


async def run_migrations_online() -> None:
    # Migrations run as the schema owner, never as the app role or the superuser.
    engine = create_async_engine(get_settings().migrator_database_url(target_database()))
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
