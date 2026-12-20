"""Accounts: registration (and, next, login)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.passwords import hash_password
from app.models import User
from app.repositories.users import create_user
from app.schemas.auth import RegisterRequest


async def register(session: AsyncSession, request: RegisterRequest) -> User:
    password_hash = await hash_password(request.password.get_secret_value())
    user = await create_user(session, request.username, password_hash)
    await session.commit()
    return user
