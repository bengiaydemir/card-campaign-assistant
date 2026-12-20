"""Database access for accounts."""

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
