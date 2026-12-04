from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    # The engine is lazy: no connection is opened until the first query.
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,  # drop dead connections (e.g. after a DB restart)
        connect_args={"timeout": settings.db_connect_timeout_seconds},
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    # expire_on_commit=False: objects stay readable after commit, which async code needs.
    return async_sessionmaker(engine, expire_on_commit=False)
