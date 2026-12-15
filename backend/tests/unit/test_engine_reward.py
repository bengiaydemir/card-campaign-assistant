from decimal import Decimal

import pytest

from app.engine.enums import RewardCalc
from app.engine.reward import reward
from tests.unit.test_engine_rules import make_campaign, make_purchase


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
