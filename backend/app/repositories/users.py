"""Database access for accounts."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User


class UsernameTakenError(Exception):
    """Another account already has this username."""


async def create_user(session: AsyncSession, username: str, password_hash: str) -> User:
    user = User(username=username, password_hash=password_hash)
    # A savepoint, so a duplicate rolls back only this insert, not the caller's transaction.
    try:
        async with session.begin_nested():
            session.add(user)
    except IntegrityError as error:
        # The unique constraint decides, not an earlier SELECT: two registrations racing for
        # the same name cannot both pass.
        if "uq_users_username" in str(error.orig):
            raise UsernameTakenError(username) from None
        raise
    return user


async def user_by_username(session: AsyncSession, username: str) -> User | None:
    return await session.scalar(select(User).where(User.username == username))


async def user_by_id(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)
