import os
from typing import Any

import pytest
from pydantic import SecretStr, ValidationError

from app.core.config import MissingCredentialsError, Settings

STRONG = "a-long-unique-production-secret"
JWT_SECRET = "k" * 32  # obviously fake, so secret scanners do not flag it


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # These tests define every value themselves: nothing may leak in from the developer's
    # .env, the container environment or CI.
    for name in list(os.environ):
        if name.startswith(("DB_", "CORS_", "ENVIRONMENT", "JWT_", "ACCESS_TOKEN_")):
            monkeypatch.delenv(name)


def make_settings(**values: Any) -> Settings:
    values.setdefault("db_app_password", SecretStr("x"))
    values.setdefault("jwt_secret", SecretStr(JWT_SECRET))
    return Settings(_env_file=None, **values)


def test_app_password_is_required() -> None:
    with pytest.raises(ValidationError, match="db_app_password"):
        Settings(_env_file=None)


def test_jwt_key_is_required_only_where_it_is_used() -> None:
    # The worker and the database jobs start without it; asking for the key then fails.
    settings = Settings(_env_file=None, db_app_password=SecretStr("x"))

    with pytest.raises(MissingCredentialsError, match="JWT_SECRET"):
        settings.jwt_signing_key()


def test_jwt_secret_must_fill_an_hs256_key() -> None:
    # Shorter than the 256-bit hash output: refused in every environment, not only production.
    with pytest.raises(ValidationError, match="jwt_secret"):
        make_settings(jwt_secret=SecretStr("x" * 31))


def test_production_rejects_the_placeholder_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        make_settings(
            environment="production",
            db_app_password=SecretStr(STRONG),
            jwt_secret=SecretStr("change-me-jwt-local-only-at-least-32-bytes"),
        )


def test_database_url_escapes_special_characters() -> None:
    settings = make_settings(db_app_password=SecretStr("p@ss:w/rd"), db_host="db", db_name="x")

    url = settings.database_url

    assert url.password == "p@ss:w/rd"
    assert url.host == "db"
    assert "p%40ss%3Aw%2Frd" in url.render_as_string(hide_password=False)


def test_each_purpose_connects_with_its_own_role() -> None:
    settings = make_settings(db_migrator_password=SecretStr("m"))

    assert settings.database_url.username == "campaigns_app"
    assert settings.migrator_database_url().username == "campaigns_migrator"
    assert settings.migrator_database_url("other").database == "other"


def test_migrator_url_requires_its_password() -> None:
    # The API container is never given the migrator password.
    with pytest.raises(MissingCredentialsError):
        make_settings().migrator_database_url()


@pytest.mark.parametrize("field", ["db_app_user", "db_reader_user"])
def test_roles_must_be_distinct(field: str) -> None:
    with pytest.raises(ValidationError, match="must differ"):
        make_settings(**{field: "campaigns_migrator"})


def test_reader_role_is_optional() -> None:
    assert make_settings().db_reader_password is None


def test_empty_reader_password_means_no_reader(monkeypatch: pytest.MonkeyPatch) -> None:
    # What compose passes for an unset ${DB_READER_PASSWORD:-}.
    monkeypatch.setenv("DB_READER_PASSWORD", "")

    assert make_settings().db_reader_password is None


def test_passwords_are_hidden_in_repr() -> None:
    settings = make_settings(
        db_app_password=SecretStr("app-secret"),
        db_migrator_password=SecretStr("migrator-secret"),
        db_admin_password=SecretStr("admin-secret"),
    )

    # Field names like "jwt_secret" aside, no value may show.
    for value in ("app-secret", "migrator-secret", "admin-secret", JWT_SECRET):
        assert value not in repr(settings)


def test_test_database_is_separate() -> None:
    assert make_settings(db_name="campaigns").test_db_name == "campaigns_test"


def test_cors_origins_are_parsed_from_json_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:3000"]')

    assert make_settings().cors_origins == ["http://localhost:3000"]


@pytest.mark.parametrize("origin", ["*", "null", "evil.example", "ftp://example.com"])
def test_cors_rejects_wildcards_and_non_http_origins(origin: str) -> None:
    with pytest.raises(ValidationError, match="explicit http"):
        make_settings(cors_origins=[origin])


@pytest.mark.parametrize("password", ["change-me-app-local-only", "short", "ci-password"])
@pytest.mark.parametrize(
    ("field", "env_name"),
    [
        ("db_app_password", "DB_APP_PASSWORD"),
        ("db_migrator_password", "DB_MIGRATOR_PASSWORD"),
        ("db_admin_password", "DB_ADMIN_PASSWORD"),
        ("db_reader_password", "DB_READER_PASSWORD"),
    ],
)
def test_production_rejects_weak_or_placeholder_passwords(
    field: str, env_name: str, password: str
) -> None:
    values: dict[str, Any] = {"environment": "production", "db_app_password": SecretStr(STRONG)}
    values[field] = SecretStr(password)

    with pytest.raises(ValidationError, match=env_name):
        make_settings(**values)


def test_production_rejects_plain_http_origins() -> None:
    with pytest.raises(ValidationError, match="https"):
        make_settings(
            environment="production",
            db_app_password=SecretStr(STRONG),
            cors_origins=["http://app.example.com"],
        )


def test_production_accepts_strong_settings() -> None:
    settings = make_settings(
        environment="production",
        db_app_password=SecretStr(STRONG),
        db_migrator_password=SecretStr(STRONG + "-migrator"),
        cors_origins=["https://app.example.com"],
    )

    assert settings.is_production


def test_development_allows_local_placeholders() -> None:
    settings = make_settings(
        db_app_password=SecretStr("change-me-app-local-only"),
        cors_origins=["http://localhost:3000"],
    )

    assert not settings.is_production
