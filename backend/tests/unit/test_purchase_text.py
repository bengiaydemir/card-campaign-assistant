from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.llm.names import named_in
from app.llm.types import ParsedPurchase
from app.services.purchase_text import Catalog, NotUnderstoodError, ground, resolve

CATALOG = Catalog(categories={"Market": 1, "Giyim": 2}, merchants={"Migros": 10, "Mavi": 20})


def parsed(**fields: Any) -> ParsedPurchase:
    return ParsedPurchase.model_validate({"amount": "1200"} | fields)


def test_merchant_and_channel_make_one_request() -> None:
    (request,) = resolve(parsed(merchant="Migros", channel="online"), CATALOG, date(2026, 12, 15))

    assert request.amount == Decimal("1200")
    assert request.on == date(2026, 12, 15)
    assert request.channel == "online"
    assert (request.merchant_id, request.category_id) == (10, None)


def test_without_a_channel_both_are_compared() -> None:
    requests = resolve(parsed(category="Giyim"), CATALOG)

    assert [r.channel for r in requests] == ["online", "in_store"]
    assert {(r.merchant_id, r.category_id) for r in requests} == {(None, 2)}


def test_merchant_wins_over_category() -> None:
    # The merchant's own category is read from the database, never from the parser.
    (request,) = resolve(parsed(merchant="Migros", category="Giyim", channel="in_store"), CATALOG)

    assert (request.merchant_id, request.category_id) == (10, None)


def test_missing_amount_is_not_understood() -> None:
    with pytest.raises(NotUnderstoodError) as error:
        resolve(parsed(amount=None, merchant="Migros"), CATALOG)

    assert error.value.field == "amount"


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({}, id="nothing"),
        pytest.param({"merchant": "Hogwarts"}, id="invented-merchant"),
        pytest.param({"category": "Uzay Turizmi"}, id="invented-category"),
        # Exact names only: a near miss is not silently matched to something else.
        pytest.param({"merchant": "migros"}, id="wrong-case"),
    ],
)
def test_no_catalog_target_is_not_understood(fields: dict[str, Any]) -> None:
    with pytest.raises(NotUnderstoodError) as error:
        resolve(parsed(**fields), CATALOG)

    assert error.value.field == "target"


def test_invented_merchant_falls_back_to_a_real_category() -> None:
    (request, _) = resolve(parsed(merchant="Hogwarts", category="Market"), CATALOG)

    assert (request.merchant_id, request.category_id) == (None, 1)


@pytest.mark.parametrize(
    "fields",
    [
        pytest.param({"amount": "0"}, id="zero"),
        pytest.param({"amount": "-5"}, id="negative"),
        pytest.param({"amount": "10.001"}, id="sub-kurus"),
        pytest.param({"amount": "100000000"}, id="beyond-limit"),
        pytest.param({"channel": "any"}, id="unknown-channel"),
        pytest.param({"merchant": "x" * 101}, id="long-name"),
        pytest.param({"user_id": 7}, id="extra-field"),
    ],
)
def test_implausible_model_output_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        parsed(**fields)


def test_catalog_names_are_sorted_and_hold_nothing_else() -> None:
    names = CATALOG.names()

    assert names.categories == ["Giyim", "Market"]
    assert names.merchants == ["Mavi", "Migros"]
    assert set(names.model_dump()) == {"categories", "merchants"}


# ---------------------------------------------------------------- grounding


@pytest.mark.parametrize(
    ("name", "text"),
    [
        pytest.param("Mavi", "Mavi'den kot", id="with-suffix"),
        pytest.param("Shell Recharge", "Shell'de şarj", id="first-word"),
        pytest.param("Amazon.com.tr", "amazon'dan kulaklık", id="punctuated-name"),
        pytest.param("İstikbal", "istikbal mobilya", id="turkish-capital-i"),
        pytest.param("FLO", "flo ayakkabı", id="lower-case"),
    ],
)
def test_merchant_named_in_the_text(name: str, text: str) -> None:
    assert named_in(name, text)


@pytest.mark.parametrize(
    ("name", "text"),
    [
        pytest.param("FLO", "markette 1.200 TL", id="absent"),
        pytest.param("Mavi", "lacivert ve kavimavi", id="inside-another-word"),
        pytest.param("Mudo", "", id="empty-text"),
    ],
)
def test_merchant_not_named_in_the_text(name: str, text: str) -> None:
    assert not named_in(name, text)


def test_ungrounded_merchant_is_dropped_but_the_category_stays() -> None:
    # A real answer from gemma3:4b to "markette 1.200 TL": a shoe store nobody mentioned.
    answer = parsed(merchant="FLO", category="Market")

    grounded = ground(answer, "markette 1.200 TL alışveriş yapacağım")

    assert (grounded.merchant, grounded.category) == (None, "Market")
    assert grounded.amount == Decimal(1200)


def test_grounded_merchant_is_kept() -> None:
    answer = parsed(merchant="Mavi")

    assert ground(answer, "Mavi'den 1.200 TL").merchant == "Mavi"
