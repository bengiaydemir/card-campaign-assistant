from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.auth import LoginRequest, RegisterRequest

PASSPHRASE = "correct horse battery"


def register(**overrides: Any) -> RegisterRequest:
    return RegisterRequest.model_validate(
        {"username": "ayse_1", "password": PASSPHRASE} | overrides
    )


@pytest.mark.parametrize(
    ("given", "stored"),
    [
        pytest.param("ayse_1", "ayse_1", id="as-is"),
        pytest.param("Ayse_1", "ayse_1", id="upper-case"),
        pytest.param("  ayse_1 ", "ayse_1", id="surrounding-spaces"),
        pytest.param("abc", "abc", id="shortest"),
        pytest.param("a" * 32, "a" * 32, id="longest"),
    ],
)
def test_username_is_normalized(given: str, stored: str) -> None:
    assert register(username=given).username == stored


@pytest.mark.parametrize(
    "username",
    [
        pytest.param("ab", id="too-short"),
        pytest.param("a" * 33, id="too-long"),
        pytest.param("ayşe", id="non-ascii"),
        pytest.param("ay se", id="inner-space"),
        pytest.param("ayse-1", id="hyphen"),
        # Cyrillic U+0430 looks like the Latin "a": it would be a second "ayse".
        pytest.param("\u0430yse", id="look-alike"),
    ],
)
def test_invalid_username_is_rejected(username: str) -> None:
    with pytest.raises(ValidationError, match="username"):
        register(username=username)


@pytest.mark.parametrize(
    "password",
    [
        pytest.param("a" * 15, id="shortest"),
        pytest.param("a" * 128, id="longest"),
        # No composition rules: a long lower-case passphrase is fine.
        pytest.param(PASSPHRASE, id="passphrase"),
    ],
)
def test_password_is_accepted(password: str) -> None:
    assert register(password=password).password.get_secret_value() == password


@pytest.mark.parametrize(
    ("password", "message"),
    [
        pytest.param("a" * 14, "at least 15", id="too-short"),
        pytest.param("a" * 129, "at most 128", id="too-long"),
    ],
)
def test_invalid_password_is_rejected(password: str, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        register(password=password)


def test_password_never_appears_in_repr() -> None:
    assert PASSPHRASE not in repr(register())


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        register(is_admin=True)


def test_login_accepts_a_password_shorter_than_todays_rule() -> None:
    # An account made under an older, shorter rule must still be able to log in.
    request = LoginRequest.model_validate({"username": "Ayse_1", "password": "short"})

    assert request.username == "ayse_1"


@pytest.mark.parametrize("password", ["", "x" * 129])
def test_login_refuses_an_empty_or_oversized_password(password: str) -> None:
    with pytest.raises(ValidationError, match="password"):
        LoginRequest.model_validate({"username": "ayse_1", "password": password})
