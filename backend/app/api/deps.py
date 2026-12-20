"""FastAPI dependencies shared by routers.

Resources live on ``app.state`` (created in ``create_app``) instead of module globals,
so every test can build an isolated app with its own settings and database.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.core.tokens import InvalidTokenError, user_id_from_token
from app.models import User
from app.repositories.users import user_by_id


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def app_settings(request: Request) -> Settings:
    """The settings this app was created with (tests pass their own to create_app)."""
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(app_settings)]

# auto_error=False: a missing header gets the same 401 as a bad token, raised below.
_bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """The account whose access token came in the Authorization header.

    The user is loaded from the database on every request, so a deleted account's tokens stop
    working at once, even before they expire. Every failure gives the same answer: the client
    learns nothing about why a token was refused.
    """
    try:
        if credentials is None:
            raise InvalidTokenError
        user_id = user_id_from_token(credentials.credentials, settings)
    except InvalidTokenError:
        user = None
    else:
        user = await user_by_id(session, user_id)
    if user is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "invalid or missing access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]
