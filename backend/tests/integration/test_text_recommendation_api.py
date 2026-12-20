import json
import logging
from decimal import Decimal
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.rate_limit import RateLimiter, RateLimits
from app.core.tokens import create_access_token
from app.llm.types import CatalogNames, ParsedPurchase, ParserError
from tests.integration.test_recommendation_service import (
    CARD,
    GROCERIES,
    MARKET,
    campaign,
    load,
    user_carrying,
)

pytestmark = pytest.mark.integration

URL = "/api/v1/recommendations/text"
DECEMBER_15 = "2026-12-15"


@pytest.fixture
async def api(api: AsyncClient, session: AsyncSession, test_settings: Settings) -> AsyncClient:
    """Signed in as a user carrying CARD, with one category campaign loaded."""
    await load(session, campaign("10% at Service Groceries"))
    user = await user_carrying(session, "text_user", CARD)
    api.headers["Authorization"] = f"Bearer {create_access_token(user.id, test_settings)}"
    return api


async def ask(api: AsyncClient, text: str) -> Any:
    return await api.post(URL, json={"text": text, "on": DECEMBER_15})


async def test_text_with_a_channel_compares_that_channel(api: AsyncClient) -> None:
    response = await ask(api, f"{MARKET}'ten 1.200 TL, mağazadan")

    assert response.status_code == 200
    body = response.json()
    assert body["understood"] == {
        "amount": "1200",
        "channel": "in_store",
        "merchant": MARKET,
        "category": None,
    }
    (result,) = body["results"]
    assert result["channel"] == "in_store"
    (offer,) = result["offers"]
    assert offer["title"] == "10% at Service Groceries"
    assert offer["reward"] == "120.00"


async def test_text_without_a_channel_compares_both(api: AsyncClient) -> None:
    response = await ask(api, f"{GROCERIES} için 1.200 TL")

    body = response.json()
    assert body["understood"]["channel"] is None
    assert body["understood"]["category"] == GROCERIES
    # The campaign is for any channel: both comparisons find it.
    assert [r["channel"] for r in body["results"]] == ["online", "in_store"]
    assert all(len(r["offers"]) == 1 for r in body["results"])


@pytest.mark.parametrize(
    ("text", "message"),
    [
        pytest.param(f"{MARKET}'ten alışveriş", "no amount found in the text", id="no-amount"),
        pytest.param(
            "Hogwarts'tan 500 TL asa",
            "no merchant or category from the catalog found in the text",
            id="no-target",
        ),
    ],
)
async def test_text_missing_something_is_a_validation_error(
    api: AsyncClient, text: str, message: str
) -> None:
    response = await ask(api, text)

    assert response.status_code == 422
    assert response.json() == {
        "detail": [{"type": "not_understood", "loc": ["body", "text"], "msg": message}]
    }


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({"text": "ab"}, id="too-short"),
        pytest.param({"text": "   ab   "}, id="short-after-trimming"),
        pytest.param({"text": "x" * 501}, id="too-long"),
        pytest.param({"text": "500 TL", "card_ids": [1]}, id="extra-field"),
    ],
)
async def test_invalid_body_is_refused(api: AsyncClient, body: dict[str, Any]) -> None:
    response = await api.post(URL, json=body)

    assert response.status_code == 422


class FailingParser:
    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        raise ParserError("connection refused to http://ollama:11434")


async def test_parser_failure_is_a_503_that_says_nothing_more(
    app: FastAPI, api: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    app.state.parser = FailingParser()

    response = await ask(api, f"{MARKET}'ten 1.200 TL")

    assert response.status_code == 503
    assert response.json() == {"detail": "the text service is unavailable"}
    assert "ollama" not in response.text
    # The cause is in the server log, for whoever runs the service.
    assert "connection refused" in caplog.text


class SpyParser:
    """Records what reaches the parser."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, CatalogNames]] = []

    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        self.seen.append((text, catalog))
        return ParsedPurchase(amount=Decimal(1200), merchant=MARKET)


async def test_only_the_text_and_catalog_names_reach_the_parser(
    app: FastAPI, api: AsyncClient
) -> None:
    spy = SpyParser()
    app.state.parser = spy

    await ask(api, f"  {MARKET}'ten 1.200 TL  ")

    ((text, catalog),) = spy.seen
    assert text == f"{MARKET}'ten 1.200 TL"  # trimmed
    assert MARKET in catalog.merchants
    assert GROCERIES in catalog.categories
    # Names only: nothing about the user, the wallet or the account.
    assert set(catalog.model_dump()) == {"categories", "merchants"}


class TransactionProbe:
    """Records whether the request's session still had a transaction open while the
    parser ran: an open one holds a pooled connection for the whole model call."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.open_during_parse: list[bool] = []

    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        self.open_during_parse.append(self.session.in_transaction())
        return ParsedPurchase(amount=Decimal(1200), merchant=MARKET)


async def test_no_transaction_is_held_while_the_parser_runs(
    app: FastAPI, api: AsyncClient, session: AsyncSession
) -> None:
    probe = TransactionProbe(session)
    app.state.parser = probe

    response = await ask(api, f"{MARKET}'ten 1.200 TL")

    assert response.status_code == 200
    # The catalog was read (and the user loaded) before, and the result queried after.
    assert probe.open_during_parse == [False]
    assert response.json()["results"][0]["offers"]


async def test_text_needs_a_signed_in_user(api: AsyncClient) -> None:
    del api.headers["Authorization"]

    assert (await ask(api, f"{MARKET}'ten 1.200 TL")).status_code == 401


async def test_text_is_rate_limited_before_the_parser_runs(app: FastAPI, api: AsyncClient) -> None:
    app.state.rate_limits = RateLimits(text=RateLimiter(1, 60))
    spy = SpyParser()
    app.state.parser = spy

    await ask(api, f"{MARKET}'ten 1.200 TL")
    response = await ask(api, f"{MARKET}'ten 1.200 TL")

    assert response.status_code == 429
    assert len(spy.seen) == 1


async def test_audit_records_the_outcome_but_never_the_text(
    api: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="app.audit")
    secret_text = f"{MARKET}'ten 1.200 TL, kızımın doğum günü"

    await ask(api, secret_text)
    await ask(api, "Hogwarts'tan 500 TL asa")

    records = [json.loads(r.getMessage()) for r in caplog.records if r.name == "app.audit"]
    assert [(r["event"], r["outcome"], r.get("missing")) for r in records] == [
        ("text_parsed", "understood", None),
        ("text_parsed", "not_understood", "target"),
    ]
    assert "doğum" not in caplog.text
    assert "Hogwarts" not in caplog.text


class InventingParser:
    """Answers with a real catalog merchant the text never names."""

    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        return ParsedPurchase(amount=Decimal(1200), merchant=MARKET, category=GROCERIES)


async def test_merchant_the_text_does_not_name_is_not_used(app: FastAPI, api: AsyncClient) -> None:
    app.state.parser = InventingParser()

    response = await ask(api, "bakkaldan 1.200 TL")

    understood = response.json()["understood"]
    assert (understood["merchant"], understood["category"]) == (None, GROCERIES)
