from decimal import Decimal

import pytest

from app.engine.enums import Channel, Payout, RewardCalc
from app.engine.ranking import NearMiss, Offer, Recommendation, recommend
from app.engine.types import CampaignRule, Purchase
from tests.unit.engine_factories import (
    DEBIT_CARD,
    GOLD_CARD,
    MARKET,
    make_campaign,
    make_installments,
    make_purchase,
    make_tiered,
)


def offers(
    purchase: Purchase, campaigns: list[CampaignRule], card_ids: list[int]
) -> tuple[Offer, ...]:
    return recommend(purchase, campaigns, card_ids).offers


def summary(found: tuple[Offer, ...]) -> list[tuple[int, int, Decimal | None]]:
    return [(offer.campaign.id, offer.card_id, offer.reward) for offer in found]


def test_higher_reward_comes_first() -> None:
    small = make_campaign(id=1, reward_value=Decimal("100"), max_reward=None)
    large = make_campaign(id=2, reward_value=Decimal("300"), max_reward=None)

    found = offers(make_purchase(), [small, large], [GOLD_CARD])

    assert summary(found) == [(2, GOLD_CARD, Decimal("300.00")), (1, GOLD_CARD, Decimal("100.00"))]


def test_percent_and_fixed_are_compared_in_tl() -> None:
    # 10% of 3,000 is 300 TL: more than a fixed 250 TL.
    fixed = make_campaign(id=1, reward_value=Decimal("250"), max_reward=None)
    percent = make_campaign(
        id=2, reward_calc=RewardCalc.PERCENT, reward_value=Decimal("10"), max_reward=None
    )

    found = offers(make_purchase(amount=Decimal("3000")), [fixed, percent], [GOLD_CARD])

    assert [offer.campaign.id for offer in found] == [2, 1]


def test_equal_reward_prefers_discount_then_cashback_then_points() -> None:
    points = make_campaign(id=1, payout=Payout.POINTS)
    cashback = make_campaign(id=2, payout=Payout.CASHBACK)
    discount = make_campaign(id=3, payout=Payout.DISCOUNT)

    found = offers(make_purchase(), [points, cashback, discount], [GOLD_CARD])

    assert [offer.campaign.payout for offer in found] == [
        Payout.DISCOUNT,
        Payout.CASHBACK,
        Payout.POINTS,
    ]


def test_campaigns_that_do_not_apply_are_left_out() -> None:
    elsewhere = make_campaign(id=1, merchant_id=MARKET)
    other_card = make_campaign(id=2, card_ids=frozenset({DEBIT_CARD}))
    applies = make_campaign(id=3)

    found = offers(make_purchase(), [elsewhere, other_card, applies], [GOLD_CARD])

    assert [offer.campaign.id for offer in found] == [3]


def test_one_offer_per_card_the_campaign_covers() -> None:
    campaign = make_campaign(card_ids=frozenset({GOLD_CARD, DEBIT_CARD}))

    found = offers(make_purchase(), [campaign], [DEBIT_CARD, GOLD_CARD, GOLD_CARD])

    assert [offer.card_id for offer in found] == [GOLD_CARD, DEBIT_CARD]


def test_nothing_applies() -> None:
    empty = Recommendation(offers=(), near_misses=())

    assert recommend(make_purchase(), [], [GOLD_CARD]) == empty
    assert recommend(make_purchase(), [make_campaign()], []) == empty


@pytest.mark.parametrize(
    ("payout", "expected"),
    [(Payout.POINTS, True), (Payout.CASHBACK, False), (Payout.DISCOUNT, False)],
)
def test_points_are_flagged(payout: Payout, expected: bool) -> None:
    assert make_campaign(payout=payout).paid_in_points is expected


def test_near_miss_says_how_much_more_and_what_it_earns() -> None:
    # 10% up to 400 TL, from 2,500 TL: at 2,000 TL it does not apply yet.
    campaign = make_campaign(
        reward_calc=RewardCalc.PERCENT, reward_value=Decimal("10"), max_reward=Decimal("400")
    )

    result = recommend(make_purchase(amount=Decimal("2000")), [campaign], [GOLD_CARD])

    assert result.offers == ()
    assert result.near_misses == (
        NearMiss(campaign, GOLD_CARD, shortfall=Decimal("500"), reward=Decimal("250.00")),
    )


@pytest.mark.parametrize(
    ("amount", "suggested"),
    [
        # The minimum is 2,500 TL, so a quarter of it is 625 TL.
        pytest.param("1875.01", True, id="just-under-a-quarter-short"),
        pytest.param("1875", False, id="exactly-a-quarter-short"),
        pytest.param("1000", False, id="far-below"),
    ],
)
def test_near_miss_only_when_less_than_a_quarter_short(amount: str, suggested: bool) -> None:
    result = recommend(make_purchase(amount=Decimal(amount)), [make_campaign()], [GOLD_CARD])

    assert bool(result.near_misses) is suggested


def test_near_miss_needs_every_other_rule_to_pass() -> None:
    # Short of the minimum, but only online: spending more in the store would not help.
    campaign = make_campaign(channel=Channel.ONLINE)

    result = recommend(make_purchase(amount=Decimal("2400")), [campaign], [GOLD_CARD])

    assert result.near_misses == ()


def test_near_misses_are_best_first() -> None:
    small = make_campaign(id=1, reward_value=Decimal("100"), max_reward=None)
    large = make_campaign(id=2, reward_value=Decimal("300"), max_reward=None)

    result = recommend(make_purchase(amount=Decimal("2400")), [small, large], [GOLD_CARD])

    assert [miss.campaign.id for miss in result.near_misses] == [2, 1]


# ---------------------------------------------------------------- tiers


def test_tiered_campaign_offers_the_step_reached_and_suggests_the_next() -> None:
    # Mavi-shaped: 300 TL from 3,000 TL, 500 TL from 5,000 TL. At 4,500 TL the second step
    # is 500 TL away, under a quarter of 5,000 TL.
    campaign = make_tiered()

    result = recommend(make_purchase(amount=Decimal("4500")), [campaign], [GOLD_CARD])

    assert summary(result.offers) == [(1, GOLD_CARD, Decimal("300.00"))]
    assert result.near_misses == (
        NearMiss(campaign, GOLD_CARD, shortfall=Decimal("500"), reward=Decimal("500.00")),
    )


@pytest.mark.parametrize(
    "amount",
    [
        pytest.param("3750", id="exactly-a-quarter-short"),
        pytest.param("5000", id="top-step-reached"),
    ],
)
def test_next_step_is_not_suggested(amount: str) -> None:
    result = recommend(make_purchase(amount=Decimal(amount)), [make_tiered()], [GOLD_CARD])

    assert len(result.offers) == 1
    assert result.near_misses == ()


def test_below_a_tiered_minimum_the_first_step_is_suggested() -> None:
    campaign = make_tiered()

    result = recommend(make_purchase(amount=Decimal("2700")), [campaign], [GOLD_CARD])

    assert result.offers == ()
    assert result.near_misses == (
        NearMiss(campaign, GOLD_CARD, shortfall=Decimal("300"), reward=Decimal("300.00")),
    )


# ---------------------------------------------------------------- installments


def test_installments_only_offer_carries_the_step_reached() -> None:
    campaign = make_installments()

    (offer,) = offers(make_purchase(amount=Decimal("3500")), [campaign], [GOLD_CARD])

    assert offer == Offer(campaign, GOLD_CARD, reward=None, installments=3)


def test_any_reward_comes_before_installments_only() -> None:
    # Installments are not turned into TL, so even a small reward is listed first.
    small_reward = make_campaign(id=1, reward_value=Decimal("50"), max_reward=None)
    six_installments = make_installments(id=2, installments=6, tiers=())

    found = offers(make_purchase(), [six_installments, small_reward], [GOLD_CARD])

    assert [offer.campaign.id for offer in found] == [1, 2]


def test_more_installments_come_first() -> None:
    three = make_installments(id=1, installments=3, tiers=())
    six = make_installments(id=2, installments=6, tiers=())

    found = offers(make_purchase(), [three, six], [GOLD_CARD])

    assert [offer.installments for offer in found] == [6, 3]


def test_equal_reward_prefers_more_installments_over_payout() -> None:
    # Points with installments beat a discount without: the reward is the same.
    points_and_installments = make_campaign(id=1, payout=Payout.POINTS, installments=3)
    discount = make_campaign(id=2, payout=Payout.DISCOUNT)

    found = offers(make_purchase(), [discount, points_and_installments], [GOLD_CARD])

    assert [offer.campaign.id for offer in found] == [1, 2]


def test_next_installment_step_is_suggested() -> None:
    # At 5,000 TL the 6-installment step is 1,000 TL away, under a quarter of 6,000 TL.
    campaign = make_installments()

    result = recommend(make_purchase(amount=Decimal("5000")), [campaign], [GOLD_CARD])

    assert result.offers == (Offer(campaign, GOLD_CARD, reward=None, installments=3),)
    assert result.near_misses == (
        NearMiss(campaign, GOLD_CARD, shortfall=Decimal("1000"), reward=None, installments=6),
    )
