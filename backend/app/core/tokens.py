"""Access tokens: short-lived JWTs signed with HS256.

The same service signs and verifies, so a shared secret (HMAC) is enough; an asymmetric key
pair would only matter if other services had to verify tokens without being able to mint them.

A token carries only the user's id (``sub``) and its issue and expiry times: no username,
no roles. Anything else is looked up in the database on each request, so it is never stale.
"""

from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

ALGORITHM = "HS256"
_REQUIRED_CLAIMS = ["sub", "iat", "exp"]


class InvalidTokenError(Exception):
    """The token is missing, malformed, wrongly signed or expired."""


def create_access_token(user_id: int, settings: Settings, now: datetime | None = None) -> str:
    issued_at = now or datetime.now(UTC)
    claims = {
        # RFC 7519 makes "sub" a string.
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(claims, settings.jwt_signing_key(), algorithm=ALGORITHM)


def user_id_from_token(token: str, settings: Settings) -> int:
    """The user id a valid token was issued for; raises InvalidTokenError otherwise."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_signing_key(),
            # Only the algorithm we sign with. The token's own "alg" header is never trusted:
            # that is how "alg: none" and algorithm-confusion forgeries get in.
            algorithms=[ALGORITHM],
            options={"require": _REQUIRED_CLAIMS},
        )
    except jwt.InvalidTokenError as error:
        raise InvalidTokenError from error
    subject = claims["sub"]
    # str.isdigit would also accept other scripts' digits ("٣"): only ASCII ids are ours.
    if not (isinstance(subject, str) and subject.isascii() and subject.isdigit()):
        raise InvalidTokenError
    return int(subject)
