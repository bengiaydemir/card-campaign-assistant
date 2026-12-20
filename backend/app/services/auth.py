"""Accounts: registration and login."""

from typing import Literal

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


class LoginFailedError(Exception):
    """The username or password is wrong. ``reason`` is for the audit log only: the client
    gets the same answer for both."""

    def __init__(self, reason: Literal["unknown_username", "wrong_password"]) -> None:
        super().__init__(reason)
        self.reason = reason


async def authenticate(session: AsyncSession, request: LoginRequest) -> User:
    """The account the username and password belong to; raises LoginFailedError otherwise.

    An unknown username and a wrong password take the same Argon2 work (see
    ``verify_password``), so response times do not tell them apart.
    """
    password = request.password.get_secret_value()
    user = await user_by_username(session, request.username)
    if user is None:
        await verify_password(None, password)  # only to spend the same time
        raise LoginFailedError("unknown_username")
    if not await verify_password(user.password_hash, password):
        raise LoginFailedError("wrong_password")
    if needs_rehash(user.password_hash):
        # The plain password is only available now: upgrade hashes made with older parameters.
        user.password_hash = await hash_password(password)
        await session.commit()
    return user
