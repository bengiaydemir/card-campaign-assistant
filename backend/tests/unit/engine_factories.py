"""Test data for the engine: one campaign and one purchase shaped like the real ones.

Each test changes only the fields it is about.
"""

from datetime import date
from decimal import Decimal
from typing import Any

from app.engine.enums import Channel, Payout, RewardCalc
from app.engine.types import CampaignRule, Purchase, Tier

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


def make_tiered(**overrides: Any) -> CampaignRule:
    """A tiered campaign shaped like Mavi's: 300 TL from 3,000 TL, 500 TL from 5,000 TL."""
    fields: dict[str, Any] = {
        "reward_value": Decimal("300"),
        "min_spend": Decimal("3000"),
        "max_reward": Decimal("500"),
        "tiers": (Tier(Decimal("5000"), Decimal("500")),),
    }
    return make_campaign(**(fields | overrides))


def make_purchase(**overrides: Any) -> Purchase:
    fields: dict[str, Any] = {
        "amount": Decimal("3000"),
        "on": date(2026, 12, 15),
        "channel": Channel.IN_STORE,
        "category_id": CLOTHING,
        "merchant_id": SHOE_SHOP,
    }
    return Purchase(**(fields | overrides))


def make_installments(**overrides: Any) -> CampaignRule:
    """An installments-only campaign shaped like Amazon's: 2 installments from 1,500 TL,
    3 from 3,000 TL, 6 from 6,000 TL, all at the cash price."""
    fields: dict[str, Any] = {
        "reward_calc": None,
        "payout": None,
        "reward_value": None,
        "max_reward": None,
        "installments": 2,
        "min_spend": Decimal("1500"),
        "tiers": (Tier(Decimal("3000"), None, 3), Tier(Decimal("6000"), None, 6)),
    }
    return make_campaign(**(fields | overrides))
