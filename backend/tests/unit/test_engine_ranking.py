from decimal import Decimal

from app.engine.enums import Payout, RewardCalc
from app.engine.ranking import Offer, rank
from tests.unit.engine_factories import (
    DEBIT_CARD,
    GOLD_CARD,
    MARKET,
    make_campaign,
    make_purchase,
)


def summary(offers: list[Offer]) -> list[tuple[int, int, Decimal]]:
    return [(offer.campaign.id, offer.card_id, offer.reward) for offer in offers]


def test_higher_reward_comes_first() -> None:
    small = make_campaign(id=1, reward_value=Decimal("100"), max_reward=None)
    large = make_campaign(id=2, reward_value=Decimal("300"), max_reward=None)

    offers = rank(make_purchase(), [small, large], [GOLD_CARD])

    assert summary(offers) == [(2, GOLD_CARD, Decimal("300.00")), (1, GOLD_CARD, Decimal("100.00"))]


def test_percent_and_fixed_are_compared_in_tl() -> None:
    # 10% of 3,000 is 300 TL: more than a fixed 250 TL.
    fixed = make_campaign(id=1, reward_value=Decimal("250"), max_reward=None)
    percent = make_campaign(
        id=2, reward_calc=RewardCalc.PERCENT, reward_value=Decimal("10"), max_reward=None
    )

    offers = rank(make_purchase(amount=Decimal("3000")), [fixed, percent], [GOLD_CARD])

    assert [offer.campaign.id for offer in offers] == [2, 1]


def test_equal_reward_prefers_discount_then_cashback_then_points() -> None:
    points = make_campaign(id=1, payout=Payout.POINTS)
    cashback = make_campaign(id=2, payout=Payout.CASHBACK)
    discount = make_campaign(id=3, payout=Payout.DISCOUNT)

    offers = rank(make_purchase(), [points, cashback, discount], [GOLD_CARD])

    assert [offer.campaign.payout for offer in offers] == [
        Payout.DISCOUNT,
        Payout.CASHBACK,
        Payout.POINTS,
    ]


def test_campaigns_that_do_not_apply_are_left_out() -> None:
    elsewhere = make_campaign(id=1, merchant_id=MARKET)
    other_card = make_campaign(id=2, card_ids=frozenset({DEBIT_CARD}))
    applies = make_campaign(id=3)

    offers = rank(make_purchase(), [elsewhere, other_card, applies], [GOLD_CARD])

    assert [offer.campaign.id for offer in offers] == [3]


def test_one_offer_per_card_the_campaign_covers() -> None:
    campaign = make_campaign(card_ids=frozenset({GOLD_CARD, DEBIT_CARD}))

    offers = rank(make_purchase(), [campaign], [DEBIT_CARD, GOLD_CARD, GOLD_CARD])

    assert [offer.card_id for offer in offers] == [GOLD_CARD, DEBIT_CARD]


def test_nothing_applies() -> None:
    assert rank(make_purchase(), [], [GOLD_CARD]) == []
    assert rank(make_purchase(), [make_campaign()], []) == []
