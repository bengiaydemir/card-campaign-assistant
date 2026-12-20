"""Account endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.api.deps import SessionDep
from app.repositories.users import UsernameTakenError
from app.schemas.auth import RegisterRequest, UserResponse
from app.services import auth

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, session: SessionDep) -> UserResponse:
    try:
        user = await auth.register(session, body)
    except UsernameTakenError:
        # This tells anyone whether a name exists. Unavoidable without an email address to
        # confirm through; registration is rate limited instead (see the threat model).
        raise HTTPException(status.HTTP_409_CONFLICT, "username is taken") from None
    return UserResponse(username=user.username)
