"""Account endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import CurrentUserDep, SessionDep, SettingsDep, limit_per_client
from app.core.tokens import create_access_token
from app.repositories.users import UsernameTakenError
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_per_client(lambda limits: limits.register))],
)
async def register(body: RegisterRequest, session: SessionDep) -> UserResponse:
    try:
        user = await auth.register(session, body)
    except UsernameTakenError:
        # This tells anyone whether a name exists. Unavoidable without an email address to
        # confirm through; registration is rate limited instead (see the threat model).
        raise HTTPException(status.HTTP_409_CONFLICT, "username is taken") from None
    return UserResponse(username=user.username)


@router.post("/login", dependencies=[Depends(limit_per_client(lambda limits: limits.login))])
async def login(body: LoginRequest, session: SessionDep, settings: SettingsDep) -> TokenResponse:
    user = await auth.authenticate(session, body)
    if user is None:
        # One message for an unknown username and a wrong password.
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenResponse(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_minutes * 60,
    )


@router.get("/me")
async def me(user: CurrentUserDep) -> UserResponse:
    """The account the access token belongs to."""
    return UserResponse(username=user.username)
