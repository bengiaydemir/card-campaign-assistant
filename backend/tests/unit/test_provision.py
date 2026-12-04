import io

import pytest
from pydantic import SecretStr

from app.core.config import MissingCredentialsError, Settings
from app.db.provision import _admin_password, quote_ident, quote_literal


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("campaigns_app", '"campaigns_app"'),
        ('evil"; DROP ROLE postgres; --', '"evil""; DROP ROLE postgres; --"'),
    ],
)
def test_quote_ident_cannot_be_broken_out_of(name: str, expected: str) -> None:
    assert quote_ident(name) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("secret", "'secret'"),
        ("x'; ALTER ROLE app SUPERUSER; --", "'x''; ALTER ROLE app SUPERUSER; --'"),
    ],
)
def test_quote_literal_cannot_be_broken_out_of(value: str, expected: str) -> None:
    assert quote_literal(value) == expected


def test_admin_password_comes_from_settings() -> None:
    settings = Settings(
        _env_file=None,
        db_app_password=SecretStr("a"),
        db_admin_password=SecretStr("admin-secret"),
    )

    assert _admin_password(settings) == "admin-secret"


def test_admin_password_is_required_without_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DB_ADMIN_PASSWORD", raising=False)
    monkeypatch.setattr("app.db.provision.sys.stdin", io.StringIO())  # not a TTY: no prompt
    settings = Settings(_env_file=None, db_app_password=SecretStr("a"))

    with pytest.raises(MissingCredentialsError):
        _admin_password(settings)
