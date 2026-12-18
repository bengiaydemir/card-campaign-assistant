from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.recommendation import MAX_CARDS, RecommendationRequest


def request(**overrides: Any) -> dict[str, Any]:
    """A valid request body, as a client would send it."""
    body: dict[str, Any] = {
        "amount": "1250.50",
        "on": "2026-12-15",
        "channel": "online",
        "merchant_id": 1,
        "card_ids": [1, 2],
    }
    return body | overrides


def test_valid_request_is_accepted() -> None:
    parsed = RecommendationRequest.model_validate(request())

    assert parsed.amount == Decimal("1250.50")
    assert parsed.channel == "online"
    assert parsed.category_id is None


def test_date_is_optional() -> None:
    body = request()
    del body["on"]

    assert RecommendationRequest.model_validate(body).on is None


def test_category_alone_is_a_target() -> None:
    parsed = RecommendationRequest.model_validate(request(merchant_id=None, category_id=3))

    assert parsed.category_id == 3


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param({"amount": "0"}, "greater than 0", id="zero-amount"),
        pytest.param({"amount": "-5"}, "greater than 0", id="negative-amount"),
        pytest.param({"amount": "10.001"}, "2 decimal places", id="sub-kurus"),
        pytest.param({"amount": "100000000"}, "8 digits before the decimal", id="huge-amount"),
        pytest.param({"amount": "NaN"}, "finite number", id="nan-amount"),
        pytest.param({"channel": "any"}, "'online' or 'in_store'", id="any-channel"),
        pytest.param({"merchant_id": None}, "exactly one of", id="no-target"),
        pytest.param({"category_id": 3}, "exactly one of", id="two-targets"),
        pytest.param({"merchant_id": 0}, "greater than 0", id="zero-id"),
        pytest.param({"merchant_id": 2**31}, "less than or equal", id="id-beyond-int4"),
        pytest.param({"card_ids": []}, "at least 1 item", id="no-cards"),
        pytest.param({"card_ids": [1, 1]}, "must not repeat", id="repeated-card"),
        pytest.param(
            {"card_ids": list(range(1, MAX_CARDS + 2))}, f"at most {MAX_CARDS} items", id="many"
        ),
        pytest.param({"user_id": 7}, "Extra inputs are not permitted", id="unknown-field"),
    ],
)
def test_invalid_request_is_refused(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        RecommendationRequest.model_validate(request(**overrides))
