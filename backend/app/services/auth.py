"""Accounts: registration and login."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.passwords import hash_password, needs_rehash, verify_password
from app.models import User
from app.repositories.users import create_user, user_by_username
from app.schemas.auth import LoginRequest, RegisterRequest


async def register(session: AsyncSession, request: RegisterRequest) -> User:
    password_hash = await hash_password(request.password.get_secret_value())
    user = await create_user(session, request.username, password_hash)
    await session.commit()
    return user


async def authenticate(session: AsyncSession, request: LoginRequest) -> User | None:
    """The account the username and password belong to, or None.

    An unknown username and a wrong password look the same to the caller, and take the same
    Argon2 work (see ``verify_password``).
    """
    password = request.password.get_secret_value()
    user = await user_by_username(session, request.username)
    if user is None:
        await verify_password(None, password)  # only to spend the same time
        return None
    if not await verify_password(user.password_hash, password):
        return None
    if needs_rehash(user.password_hash):
        # The plain password is only available now: upgrade hashes made with older parameters.
        user.password_hash = await hash_password(password)
        await session.commit()
    return user
