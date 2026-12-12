from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.engine.enums import Channel, Payout, RewardCalc
from app.engine.rules import APPLIES, Check, Reason, check
from app.engine.types import CampaignRule, Purchase

GROCERIES, CLOTHING = 1, 2
MARKET, SHOE_SHOP = 10, 20
GOLD_CARD, DEBIT_CARD = 100, 200


def make_campaign(**overrides: Any) -> CampaignRule:
    """A merchant campaign shaped like the real ones: 300 TL on 2,500 TL at one shop."""
    fields: dict[str, Any] = {
        "id": 1,
        "bank": "Test Bank",
        "title": "300 TL at Shoe Shop",
        "merchant_id": SHOE_SHOP,
        "category_id": None,
        "reward_calc": RewardCalc.FIXED,
        "payout": Payout.POINTS,
        "reward_value": Decimal("300"),
        "min_spend": Decimal("2500"),
        "min_spend_per_transaction": True,
        "max_reward": Decimal("300"),
        "channel": Channel.ANY,
        "starts_at": date(2026, 12, 1),
        "ends_at": date(2026, 12, 31),
        "requires_enrollment": True,
        "source_url": "https://example.com/campaigns/test",
        "card_ids": frozenset({GOLD_CARD}),
    }
    return CampaignRule(**(fields | overrides))


def make_purchase(**overrides: Any) -> Purchase:
    fields: dict[str, Any] = {
        "amount": Decimal("3000"),
        "on": date(2026, 12, 15),
        "channel": Channel.IN_STORE,
        "category_id": CLOTHING,
        "merchant_id": SHOE_SHOP,
    }
    return Purchase(**(fields | overrides))


def test_matching_purchase_applies() -> None:
    result = check(make_campaign(), make_purchase(), GOLD_CARD)

    assert result == APPLIES
    assert result.applies


@pytest.mark.parametrize(
    ("campaign", "purchase", "card", "expected"),
    [
        pytest.param(
            {}, {"merchant_id": MARKET}, GOLD_CARD, Reason.OTHER_TARGET, id="other-merchant"
        ),
        pytest.param(
            {}, {"merchant_id": None}, GOLD_CARD, Reason.OTHER_TARGET, id="merchant-unknown"
        ),
        pytest.param(
            {"merchant_id": None, "category_id": GROCERIES},
            {},
            GOLD_CARD,
            Reason.OTHER_TARGET,
            id="other-category",
        ),
        pytest.param(
            {}, {"on": date(2026, 11, 30)}, GOLD_CARD, Reason.NOT_STARTED, id="day-before"
        ),
        pytest.param({}, {"on": date(2027, 1, 1)}, GOLD_CARD, Reason.ENDED, id="day-after"),
        pytest.param(
            {"channel": Channel.ONLINE}, {}, GOLD_CARD, Reason.OTHER_CHANNEL, id="online-only"
        ),
        pytest.param(
            {"channel": Channel.IN_STORE},
            {"channel": Channel.ONLINE},
            GOLD_CARD,
            Reason.OTHER_CHANNEL,
            id="in-store-only",
        ),
        pytest.param({}, {}, DEBIT_CARD, Reason.CARD_NOT_INCLUDED, id="card-excluded"),
        pytest.param(
            {}, {"amount": Decimal("2499.99")}, GOLD_CARD, Reason.BELOW_MIN_SPEND, id="just-below"
        ),
    ],
)
def test_campaign_does_not_apply(
    campaign: dict[str, Any], purchase: dict[str, Any], card: int, expected: Reason
) -> None:
    result = check(make_campaign(**campaign), make_purchase(**purchase), card)

    assert result.reason is expected
    assert not result.applies


@pytest.mark.parametrize(
    ("campaign", "purchase"),
    [
        pytest.param({}, {"on": date(2026, 12, 1)}, id="first-day"),
        pytest.param({}, {"on": date(2026, 12, 31)}, id="last-day"),
        pytest.param({}, {"amount": Decimal("2500")}, id="exactly-min-spend"),
        pytest.param({"min_spend": None, "min_spend_per_transaction": None}, {}, id="no-minimum"),
        pytest.param({"channel": Channel.ONLINE}, {"channel": Channel.ONLINE}, id="online"),
        # A category campaign covers every merchant in it...
        pytest.param({"merchant_id": None, "category_id": CLOTHING}, {}, id="category"),
        # ...and purchases where only the category is known.
        pytest.param(
            {"merchant_id": None, "category_id": CLOTHING},
            {"merchant_id": None},
            id="category-merchant-unknown",
        ),
    ],
)
def test_campaign_applies(campaign: dict[str, Any], purchase: dict[str, Any]) -> None:
    assert check(make_campaign(**campaign), make_purchase(**purchase), GOLD_CARD) == APPLIES


def test_shortfall_says_how_much_more_to_spend() -> None:
    result = check(make_campaign(), make_purchase(amount=Decimal("2000")), GOLD_CARD)

    assert result == Check(Reason.BELOW_MIN_SPEND, shortfall=Decimal("500"))


def test_cumulative_minimum_is_checked_against_this_purchase() -> None:
    # "Toplamda 3.000 TL": earlier purchases are not known yet, so this one alone counts.
    campaign = make_campaign(min_spend_per_transaction=False, min_spend=Decimal("3000"))

    result = check(campaign, make_purchase(amount=Decimal("1000")), GOLD_CARD)

    assert result == Check(Reason.BELOW_MIN_SPEND, shortfall=Decimal("2000"))


def test_other_target_is_reported_before_everything_else() -> None:
    # Wrong merchant, wrong date, wrong card: the target decides whether it is worth showing.
    campaign = replace(make_campaign(), ends_at=date(2026, 12, 2))

    result = check(campaign, make_purchase(merchant_id=MARKET), DEBIT_CARD)

    assert result.reason is Reason.OTHER_TARGET


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param({"amount": Decimal("0")}, "must be positive", id="zero-amount"),
        pytest.param({"amount": Decimal("-1")}, "must be positive", id="negative-amount"),
        pytest.param({"channel": Channel.ANY}, "online or in a store", id="channel-any"),
    ],
)
def test_invalid_purchase_is_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make_purchase(**overrides)
