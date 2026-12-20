import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import RateLimiter, RateLimits
from app.models import Card
from tests.integration.test_recommendation_service import CARD, id_of, load

pytestmark = pytest.mark.integration

PASSPHRASE = "correct horse battery"
REGISTER = "/api/v1/auth/register"
LOGIN = "/api/v1/auth/login"


@pytest.fixture(autouse=True)
def capture_audit(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="app.audit")


def events(caplog: pytest.LogCaptureFixture) -> list[dict[str, Any]]:
    """The audit records so far, without their timestamps."""
    records = [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.audit"]
    for record in records:
        del record["at"]
    return records


async def register(api: AsyncClient, username: str = "ayse_1") -> None:
    await api.post(REGISTER, json={"username": username, "password": PASSPHRASE})


async def sign_in(api: AsyncClient) -> str:
    await register(api)
    response = await api.post(LOGIN, json={"username": "ayse_1", "password": PASSPHRASE})
    token: str = response.json()["access_token"]
    api.headers["Authorization"] = f"Bearer {token}"
    return token


async def test_registration_is_recorded(api: AsyncClient, caplog: pytest.LogCaptureFixture) -> None:
    await register(api)
    await register(api)

    first, second = events(caplog)
    assert first == {
        "event": "register",
        "outcome": "succeeded",
        "client": "127.0.0.1",
        "user_id": first["user_id"],
        "username": "ayse_1",
    }
    assert isinstance(first["user_id"], int)
    assert second == {
        "event": "register",
        "outcome": "refused",
        "client": "127.0.0.1",
        "user_id": None,
        "username": "ayse_1",
        "reason": "username_taken",
    }


@pytest.mark.parametrize(
    ("username", "password", "reason"),
    [
        pytest.param("ayse_1", "a wrong passphrase", "wrong_password", id="wrong-password"),
        pytest.param("nobody", PASSPHRASE, "unknown_username", id="unknown-username"),
    ],
)
async def test_failed_login_records_the_real_reason(
    api: AsyncClient, caplog: pytest.LogCaptureFixture, username: str, password: str, reason: str
) -> None:
    await register(api)

    response = await api.post(LOGIN, json={"username": username, "password": password})

    # The client still gets one answer for both; only the log tells them apart.
    assert response.json() == {"detail": "invalid username or password"}
    *_, failed = events(caplog)
    assert failed == {
        "event": "login",
        "outcome": "failed",
        "client": "127.0.0.1",
        "user_id": None,
        "username": username,
        "reason": reason,
    }


async def test_secrets_never_reach_the_log(
    api: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    token = await sign_in(api)
    await api.post(LOGIN, json={"username": "ayse_1", "password": "a wrong passphrase"})

    assert [(e["event"], e["outcome"]) for e in events(caplog)] == [
        ("register", "succeeded"),
        ("login", "succeeded"),
        ("login", "failed"),
    ]
    # Not in the audit log, nor anywhere else in the app's log.
    for secret in (PASSPHRASE, "a wrong passphrase", token, "$argon2id$"):
        assert secret not in caplog.text


async def test_wallet_changes_are_recorded(
    api: AsyncClient, session: AsyncSession, caplog: pytest.LogCaptureFixture
) -> None:
    await load(session)
    await sign_in(api)
    card_id = await id_of(session, Card, CARD)
    caplog.clear()

    await api.put(f"/api/v1/me/cards/{card_id}")
    await api.put(f"/api/v1/me/cards/{card_id}")
    await api.put("/api/v1/me/cards/2147483647")
    await api.delete(f"/api/v1/me/cards/{card_id}")
    await api.delete(f"/api/v1/me/cards/{card_id}")

    assert [(e["event"], e["outcome"], e["card_id"], e.get("reason")) for e in events(caplog)] == [
        ("card_added", "succeeded", card_id, None),
        ("card_added", "unchanged", card_id, None),
        ("card_added", "refused", 2147483647, "unknown_card"),
        ("card_removed", "succeeded", card_id, None),
        ("card_removed", "unchanged", card_id, None),
    ]
    assert {e["username"] for e in events(caplog)} == {None}
    assert len({e["user_id"] for e in events(caplog)}) == 1


async def test_rate_limit_refusals_are_recorded(
    app: FastAPI, api: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    app.state.rate_limits = RateLimits(login=RateLimiter(1, 60))

    for _ in range(2):
        await api.post(LOGIN, json={"username": "ayse_1", "password": PASSPHRASE})

    *_, refused = events(caplog)
    assert refused == {
        "event": "rate_limited",
        "outcome": "refused",
        "client": "127.0.0.1",
        "user_id": None,
        "username": None,
        "limit": "login",
    }
