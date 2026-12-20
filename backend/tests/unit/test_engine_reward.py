from decimal import Decimal

import pytest

from app.engine.enums import RewardCalc
from app.engine.reward import installments, next_step, reward
from app.engine.types import Tier
from tests.unit.engine_factories import (
    make_campaign,
    make_installments,
    make_purchase,
    make_tiered,
)


def test_fixed_reward_is_the_value() -> None:
    assert reward(make_campaign(), make_purchase()) == Decimal("300.00")


@pytest.mark.parametrize(
    ("amount", "max_reward", "expected"),
    [
        ("1000", None, "100.00"),  # 10% of 1,000
        ("2000", "150", "150.00"),  # 200 capped at 150
        ("1000", "150", "100.00"),  # under the cap
        ("123.45", None, "12.35"),  # 12.345 rounds half up
    ],
)
def test_percent_reward(amount: str, max_reward: str | None, expected: str) -> None:
    campaign = make_campaign(
        reward_calc=RewardCalc.PERCENT,
        reward_value=Decimal("10"),
        max_reward=None if max_reward is None else Decimal(max_reward),
    )
    purchase = make_purchase(amount=Decimal(amount))

    assert reward(campaign, purchase) == Decimal(expected)


# ---------------------------------------------------------------- tiers


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        pytest.param("3000", "300.00", id="first-step"),
        pytest.param("4999.99", "300.00", id="just-under-the-second"),
        pytest.param("5000", "500.00", id="second-step"),
        pytest.param("20000", "500.00", id="far-above-the-top"),
    ],
)
def test_tiered_reward_is_the_highest_step_reached(amount: str, expected: str) -> None:
    purchase = make_purchase(amount=Decimal(amount))

    assert reward(make_tiered(), purchase) == Decimal(expected)


def test_percent_tiers_are_rates_and_keep_the_cap() -> None:
    # 5% from 1,000 TL, 10% from 4,000 TL, never more than 300 TL.
    campaign = make_campaign(
        reward_calc=RewardCalc.PERCENT,
        reward_value=Decimal("5"),
        min_spend=Decimal("1000"),
        max_reward=Decimal("300"),
        tiers=(Tier(Decimal("4000"), Decimal("10")),),
    )

    assert reward(campaign, make_purchase(amount=Decimal("2000"))) == Decimal("100.00")
    assert reward(campaign, make_purchase(amount=Decimal("4000"))) == Decimal("300.00")


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        pytest.param("2000", "5000", id="below-the-first-step"),
        pytest.param("3000", "5000", id="on-the-first-step"),
        pytest.param("5000", None, id="on-the-top"),
    ],
)
def test_next_step(amount: str, expected: str | None) -> None:
    found = next_step(make_tiered(), Decimal(amount))

    assert found == (None if expected is None else Decimal(expected))


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        pytest.param("1500", 2, id="first-step"),
        pytest.param("2999.99", 2, id="just-below-second"),
        pytest.param("3000", 3, id="second-step"),
        pytest.param("10000", 6, id="above-top"),
    ],
)
def test_installments_are_the_highest_step_reached(amount: str, expected: int) -> None:
    purchase = make_purchase(amount=Decimal(amount))

    assert installments(make_installments(), purchase) == expected


def test_installments_only_campaign_has_no_reward() -> None:
    assert reward(make_installments(), make_purchase()) is None


def test_reward_campaign_has_no_installments() -> None:
    assert installments(make_campaign(), make_purchase()) is None


def test_reward_and_installments_come_together() -> None:
    campaign = make_campaign(installments=3)

    assert (reward(campaign, make_purchase()), installments(campaign, make_purchase())) == (
        Decimal("300.00"),
        3,
    )


def test_campaign_without_tiers_has_no_next_step() -> None:
    assert next_step(make_campaign(), Decimal("100")) is None
