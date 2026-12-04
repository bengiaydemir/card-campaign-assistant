"""Application settings, read only from environment variables (12-factor).

Every value can be overridden by an env var with the same name in upper case,
e.g. ``DB_HOST``. A local ``.env`` file is read for convenience in development;
secrets never live in code or in the repository.

Database access is split into three roles (least privilege), each with its own credentials:

* **app**      (``DB_APP_*``)      used by the API and worker: data access only (DML).
* **migrator** (``DB_MIGRATOR_*``) owns the schema, used only by Alembic: DDL.
* **admin**    (``DB_ADMIN_*``)    superuser, used only to provision the two roles above.

A process receives only the credentials it needs: the API container never sees the migrator
or admin password, so an SQL injection cannot change the schema or escape the database.
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

MIN_PRODUCTION_PASSWORD_LENGTH = 16
# Placeholders that ship in this repo (.env.example, CI, tests): never acceptable in production.
KNOWN_WEAK_PASSWORDS = frozenset(
    {
        "change-me-app-local-only",
        "change-me-migrator-local-only",
        "change-me-admin-local-only",
        "ci-password",
        "postgres",
    }
)


class MissingCredentialsError(RuntimeError):
    """A tool needs credentials that were deliberately not given to this process."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # The single .env lives at the repo root. "../.env" finds it when running locally from
        # backend/ (uvicorn, alembic, pytest); ".env" when started from the root. Missing files
        # are skipped, and real environment variables (Docker, CI) always take precedence.
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Card Campaign Assistant"
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"

    # --- Database
    db_host: str = "localhost"
    db_port: int = 5432
    db_name: str = "campaigns"
    db_connect_timeout_seconds: float = 5.0

    # The app password has no default on purpose: the app refuses to start without it.
    db_app_user: str = "campaigns_app"
    db_app_password: SecretStr
    # Optional: only the migration job and the provisioning tool receive these.
    db_migrator_user: str = "campaigns_migrator"
    db_migrator_password: SecretStr | None = None
    db_admin_user: str = "postgres"
    db_admin_password: SecretStr | None = None

    # JSON list, e.g. CORS_ORIGINS='["http://localhost:3000"]'. Empty = no cross-origin access.
    cors_origins: list[str] = []

    @field_validator("cors_origins")
    @classmethod
    def _explicit_origins_only(cls, origins: list[str]) -> list[str]:
        # A wildcard (or "null", sent by sandboxed iframes and file:// pages) would let any
        # site call the API from a victim's browser. Origins must be listed one by one.
        for origin in origins:
            if origin in {"*", "null"} or not origin.startswith(("https://", "http://")):
                raise ValueError(f"CORS origin must be an explicit http(s) origin: {origin!r}")
        return origins

    @model_validator(mode="after")
    def _distinct_roles(self) -> "Settings":
        # Reusing one role for two purposes would silently undo the privilege separation.
        roles = [self.db_app_user, self.db_migrator_user, self.db_admin_user]
        if len(set(roles)) != len(roles):
            raise ValueError("DB_APP_USER, DB_MIGRATOR_USER and DB_ADMIN_USER must differ")
        return self

    @model_validator(mode="after")
    def _production_guardrails(self) -> "Settings":
        # Fail fast at startup instead of running production with development defaults.
        if self.environment != "production":
            return self
        secrets = {
            "DB_APP_PASSWORD": self.db_app_password,
            "DB_MIGRATOR_PASSWORD": self.db_migrator_password,
            "DB_ADMIN_PASSWORD": self.db_admin_password,
        }
        for name, secret in secrets.items():
            if secret is None:
                continue
            value = secret.get_secret_value()
            if len(value) < MIN_PRODUCTION_PASSWORD_LENGTH or value in KNOWN_WEAK_PASSWORDS:
                raise ValueError(
                    f"{name} must be a unique secret of at least "
                    f"{MIN_PRODUCTION_PASSWORD_LENGTH} characters in production"
                )
        if any(not origin.startswith("https://") for origin in self.cors_origins):
            raise ValueError("CORS origins must use https:// in production")
        return self

    @property
    def test_db_name(self) -> str:
        """The separate database used by the test suite; never the development one."""
        return f"{self.db_name}_test"

    def _url(self, user: str, password: SecretStr, database: str) -> URL:
        # URL.create escapes special characters in the password, unlike string formatting.
        return URL.create(
            drivername="postgresql+asyncpg",
            username=user,
            password=password.get_secret_value(),
            host=self.db_host,
            port=self.db_port,
            database=database,
        )

    @property
    def database_url(self) -> URL:
        """Connection for the API and worker (app role, DML only)."""
        return self._url(self.db_app_user, self.db_app_password, self.db_name)

    def migrator_database_url(self, database: str | None = None) -> URL:
        """Connection for Alembic (schema owner), to ``database`` or the main database."""
        if self.db_migrator_password is None:
            raise MissingCredentialsError("DB_MIGRATOR_PASSWORD is required to run migrations")
        return self._url(self.db_migrator_user, self.db_migrator_password, database or self.db_name)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    """Settings are parsed once per process and then reused."""
    return Settings()  # required values come from the environment
