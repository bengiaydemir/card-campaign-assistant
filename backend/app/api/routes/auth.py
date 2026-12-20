"""Account endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import CurrentUserDep, SessionDep, SettingsDep, limit_per_client
from app.core.audit import audit
from app.core.tokens import create_access_token
from app.repositories.users import UsernameTakenError
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_per_client("register"))],
)
async def register(body: RegisterRequest, request: Request, session: SessionDep) -> UserResponse:
    try:
        user = await auth.register(session, body)
    except UsernameTakenError:
        audit("register", "refused", request, username=body.username, reason="username_taken")
        # This tells anyone whether a name exists. Unavoidable without an email address to
        # confirm through; registration is rate limited instead (see the threat model).
        raise HTTPException(status.HTTP_409_CONFLICT, "username is taken") from None
    audit("register", "succeeded", request, user_id=user.id, username=user.username)
    return UserResponse(username=user.username)


@router.post("/login", dependencies=[Depends(limit_per_client("login"))])
async def login(
    body: LoginRequest, request: Request, session: SessionDep, settings: SettingsDep
) -> TokenResponse:
    try:
        user = await auth.authenticate(session, body)
    except auth.LoginFailedError as failure:
        # The reason stays in the log; the client gets one message for both.
        audit("login", "failed", request, username=body.username, reason=failure.reason)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    audit("login", "succeeded", request, user_id=user.id, username=user.username)
    return TokenResponse(
        access_token=create_access_token(user.id, settings),
        expires_in=settings.access_token_minutes * 60,
    )


@router.get("/me")
async def me(user: CurrentUserDep) -> UserResponse:
    """The account the access token belongs to."""
    return UserResponse(username=user.username)
