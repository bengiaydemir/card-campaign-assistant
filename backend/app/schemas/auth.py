"""Request and response bodies of the account endpoints."""

from typing import Annotated

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
)

from app.models.user import USERNAME_PATTERN


def _normalize(value: object) -> object:
    # Before the pattern check, so "Ali " is accepted as "ali" rather than refused.
    return value.strip().lower() if isinstance(value, str) else value


# Stored in lower case, so "Ali" and "ali" are the same account; the database checks the
# same pattern again.
Username = Annotated[str, BeforeValidator(_normalize), StringConstraints(pattern=USERNAME_PATTERN)]

# NIST SP 800-63B: at least 15 characters when the password is the only factor, no
# composition rules (they push people to predictable patterns), and a maximum generous enough
# for passphrases. The maximum also bounds the work a single request can ask the hasher for.
# SecretStr keeps the password out of logs and reprs.
Password = Annotated[SecretStr, Field(min_length=15, max_length=128)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: Username
    password: Password


class UserResponse(BaseModel):
    """An account as the API shows it: never the password hash."""

    username: str
