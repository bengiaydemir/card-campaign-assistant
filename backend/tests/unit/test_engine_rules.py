from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.engine.enums import Channel
from app.engine.rules import APPLIES, Check, Reason, check
from app.engine.types import Tier
from tests.unit.engine_factories import (
    CLOTHING,
    DEBIT_CARD,
    GOLD_CARD,
    GROCERIES,
    MARKET,
    make_campaign,
    make_purchase,
    make_tiered,
)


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


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param({"min_spend": None}, "needs a min_spend", id="no-first-step"),
        pytest.param({"min_spend": Decimal("5000")}, "must rise", id="same-as-first"),
        pytest.param(
            {
                "tiers": (
                    Tier(Decimal("7000"), Decimal("700")),
                    Tier(Decimal("5000"), Decimal("500")),
                )
            },
            "must rise",
            id="out-of-order",
        ),
    ],
)
def test_invalid_tiers_are_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make_tiered(**overrides)


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param({"payout": None}, "calc, payout and value together", id="half-reward"),
        pytest.param(
            {"reward_calc": None, "payout": None, "reward_value": None},
            "a reward, installments or both",
            id="gives-nothing",
        ),
    ],
)
def test_invalid_benefits_are_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make_campaign(**overrides)


@pytest.mark.parametrize(
    "tier",
    [
        pytest.param(Tier(Decimal("5000"), Decimal("500"), 6), id="reward-tier-adds-installments"),
        pytest.param(Tier(Decimal("5000"), None, None), id="tier-gives-nothing"),
    ],
)
def test_tier_must_give_what_its_campaign_gives(tier: Tier) -> None:
    with pytest.raises(ValueError, match="same kinds of benefit"):
        make_tiered(tiers=(tier,))
