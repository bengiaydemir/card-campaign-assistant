from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
import pytest

from app.core.config import Settings
from app.core.tokens import InvalidTokenError, create_access_token, user_id_from_token

OTHER_SECRET = "another-secret-that-is-32-bytes-long"


def forge(claims: dict[str, Any], key: str, algorithm: str = "HS256") -> str:
    return jwt.encode(claims, key, algorithm=algorithm)


def valid_claims(**overrides: Any) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {"sub": "7", "iat": now, "exp": now + timedelta(minutes=5)} | overrides


def test_token_gives_back_the_user_id(test_settings: Settings) -> None:
    token = create_access_token(7, test_settings)

    assert user_id_from_token(token, test_settings) == 7


def test_token_carries_only_id_and_times(test_settings: Settings) -> None:
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    token = create_access_token(7, test_settings, now=now)

    claims = jwt.decode(token, options={"verify_signature": False, "verify_exp": False})
    assert claims == {
        "sub": "7",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=test_settings.access_token_minutes)).timestamp()),
    }


def test_expired_token_is_refused(test_settings: Settings) -> None:
    long_ago = datetime.now(UTC) - timedelta(minutes=test_settings.access_token_minutes + 1)
    token = create_access_token(7, test_settings, now=long_ago)

    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)


def test_token_signed_with_another_secret_is_refused(test_settings: Settings) -> None:
    with pytest.raises(InvalidTokenError):
        user_id_from_token(forge(valid_claims(), OTHER_SECRET), test_settings)


def test_tampered_token_is_refused(test_settings: Settings) -> None:
    # Swap the payload for one naming another user, keep the original signature.
    header, _, signature = create_access_token(7, test_settings).split(".")
    _, payload, _ = forge(valid_claims(sub="1"), OTHER_SECRET).split(".")

    with pytest.raises(InvalidTokenError):
        user_id_from_token(f"{header}.{payload}.{signature}", test_settings)


def test_unsigned_token_is_refused(test_settings: Settings) -> None:
    # "alg": "none" with an empty signature: accepted by libraries that trust the header.
    token = jwt.encode(valid_claims(), None, algorithm="none")

    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)


# Forging it warns that the key is short for HS512: expected, it is the attacker's token.
@pytest.mark.filterwarnings("ignore::jwt.warnings.InsecureKeyLengthWarning")
def test_token_with_another_hmac_algorithm_is_refused(test_settings: Settings) -> None:
    # Even signed with the right secret: only the algorithm we sign with is accepted.
    token = forge(valid_claims(), test_settings.jwt_signing_key(), "HS512")

    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)


@pytest.mark.parametrize("claim", ["sub", "iat", "exp"])
def test_token_without_a_required_claim_is_refused(test_settings: Settings, claim: str) -> None:
    claims = valid_claims()
    del claims[claim]
    token = forge(claims, test_settings.jwt_signing_key())

    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)


@pytest.mark.parametrize("subject", ["ayse", "-1", "1.5", "\u0663", ""])
def test_token_whose_subject_is_not_an_id_is_refused(test_settings: Settings, subject: str) -> None:
    token = forge(valid_claims(sub=subject), test_settings.jwt_signing_key())

    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)


@pytest.mark.parametrize("token", ["", "not-a-jwt", "a.b.c"])
def test_garbage_is_refused(test_settings: Settings, token: str) -> None:
    with pytest.raises(InvalidTokenError):
        user_id_from_token(token, test_settings)
