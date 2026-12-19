from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from app.db.seed.schemas import CampaignSeed, SeedData, read_seed_dir


def campaign(**overrides: Any) -> dict[str, Any]:
    """A valid campaign entry, as it would come out of campaigns.yaml."""
    fields: dict[str, Any] = {
        "bank": "Test Bank",
        "title": "10% at Test Market",
        "merchant": "Test Market",
        "reward": {"calc": "percent", "payout": "points", "value": 10},
        "min_spend": {"amount": 500, "per_transaction": True},
        "max_reward": 200,
        "channel": "any",
        "starts_at": "2026-12-01",
        "ends_at": "2026-12-31",
        "requires_enrollment": True,
        "cards": ["Test Card"],
        # example.com is reserved for documentation: tests never point at a real bank.
        "source_url": "https://example.com/campaigns/test",
    }
    return fields | overrides


def seed(**overrides: Any) -> dict[str, Any]:
    """A valid set of seed files: one bank, one category, one campaign."""
    data: dict[str, Any] = {
        "banks": [{"name": "Test Bank", "cards": ["Test Card", "Other Card"]}],
        "categories": [{"name": "Groceries", "merchants": ["Test Market"]}],
        "campaigns": [campaign()],
    }
    return data | overrides


# ---------------------------------------------------------------- one campaign


def test_valid_campaign_is_accepted() -> None:
    parsed = CampaignSeed.model_validate(campaign())

    assert parsed.reward is not None
    assert parsed.reward.value == 10
    assert parsed.min_spend is not None
    assert parsed.min_spend.per_transaction is True


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param({"merchant": None}, "exactly one of merchant or category", id="no-target"),
        pytest.param(
            {"category": "Groceries"}, "exactly one of merchant or category", id="two-targets"
        ),
        pytest.param({"title": "   "}, "at least 1 character", id="blank-title"),
        pytest.param(
            {"reward": {"calc": "percent", "payout": "points", "value": "100.01"}},
            "percent reward cannot be above 100",
            id="percent-over-100",
        ),
        pytest.param(
            {"reward": {"calc": "fixed", "payout": "points", "value": 0}},
            "greater than 0",
            id="zero-reward",
        ),
        pytest.param(
            {"reward": {"calc": "fixed", "payout": "miles", "value": 10}},
            "payout",
            id="unknown-payout",
        ),
        pytest.param(
            {"min_spend": {"amount": 500}}, "per_transaction", id="min-spend-without-scope"
        ),
        pytest.param({"max_reward": -5}, "greater than 0", id="negative-cap"),
        pytest.param({"channel": "mail"}, "channel", id="unknown-channel"),
        pytest.param({"ends_at": "2026-11-30"}, "ends_at is before starts_at", id="ends-early"),
        pytest.param(
            {"source_url": "http://example.com/campaigns/test"}, "pattern", id="plain-http"
        ),
        pytest.param({"source_url": "javascript:alert(1)"}, "pattern", id="javascript-url"),
        pytest.param({"source_url": "https://example.com/a b"}, "pattern", id="whitespace-in-url"),
        pytest.param({"cards": []}, "cards is empty", id="no-cards"),
        pytest.param({"cards": "Test Card"}, "cards", id="card-not-in-a-list"),
        pytest.param({"cards": {"all_except": []}}, "at least 1 item", id="empty-all-except"),
        pytest.param({"max_rewards": 100}, "Extra inputs are not permitted", id="misspelt-key"),
        pytest.param({"reward": None}, "give a reward, installments or both", id="gives-nothing"),
        pytest.param(
            {"reward": None, "installments": 6}, "max_reward needs a reward", id="cap-no-reward"
        ),
        pytest.param({"installments": 1}, "greater than or equal to 2", id="one-installment"),
        pytest.param({"installments": 37}, "less than or equal to 36", id="many-installments"),
    ],
)
def test_invalid_campaign_is_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CampaignSeed.model_validate(campaign(**overrides))


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param(
            {"reward": {"calc": "percent", "payout": "cashback", "value": 100}},
            id="percent-exactly-100",
        ),
        pytest.param(
            {"reward": {"calc": "fixed", "payout": "discount", "value": 1500}},
            id="fixed-over-100",
        ),
        pytest.param({"min_spend": None, "max_reward": None}, id="no-minimum-no-cap"),
        pytest.param({"merchant": None, "category": "Groceries"}, id="category-target"),
        pytest.param({"ends_at": "2026-12-01"}, id="single-day"),
        pytest.param({"cards": "all"}, id="all-cards"),
        pytest.param({"cards": {"all_except": ["Other Card"]}}, id="all-except"),
        pytest.param({"reward": None, "max_reward": None, "installments": 6}, id="installments"),
        pytest.param({"installments": 3}, id="reward-and-installments"),
        pytest.param({"installments": 2}, id="fewest-installments"),
        pytest.param({"installments": 36}, id="most-installments"),
    ],
)
def test_boundary_campaign_is_accepted(overrides: dict[str, Any]) -> None:
    CampaignSeed.model_validate(campaign(**overrides))


# ---------------------------------------------------------------- tiers

# The fixture campaign is the first step: 10% from 500 TL, capped at 200 TL.
FIXED_FIRST_STEP: dict[str, Any] = {
    "reward": {"calc": "fixed", "payout": "points", "value": 300},
    "min_spend": {"amount": 3000, "per_transaction": True},
    "max_reward": 500,
}


def test_tiered_campaign_is_accepted() -> None:
    parsed = CampaignSeed.model_validate(
        campaign(**FIXED_FIRST_STEP, tiers=[{"min_spend": 5000, "value": 500}])
    )

    assert [(tier.min_spend, tier.value) for tier in parsed.tiers] == [
        (Decimal("5000"), Decimal("500"))
    ]


def test_campaign_without_tiers_has_none() -> None:
    assert CampaignSeed.model_validate(campaign()).tiers == []


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param(
            {"min_spend": None, "tiers": [{"min_spend": 5000, "value": 500}]},
            "tiers need a min_spend",
            id="no-first-step",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 3000, "value": 400}]},
            "more spending than the last",
            id="same-spend-as-first",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 5000, "value": 300}]},
            "give more than the last",
            id="same-pay-as-first",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 7000, "value": 700}, {"min_spend": 5000, "value": 500}]},
            "more spending than the last",
            id="out-of-order",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 5000, "value": 600}]},
            "max_reward is below the top tier",
            id="cap-below-top",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 5000, "value": 0}]}, "greater than 0", id="zero-value"
        ),
        pytest.param(
            {"tiers": [{"min_spend": 5000, "value": 500, "rate": 1}]},
            "Extra inputs are not permitted",
            id="misspelt-key",
        ),
    ],
)
def test_invalid_tiers_are_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CampaignSeed.model_validate(campaign(**(FIXED_FIRST_STEP | overrides)))


def test_percent_tier_cannot_go_above_100() -> None:
    # The fixture is a 10% campaign; its tiers are percentages too.
    with pytest.raises(ValidationError, match="percent reward cannot be above 100"):
        CampaignSeed.model_validate(campaign(tiers=[{"min_spend": 1000, "value": "100.01"}]))


def test_percent_tier_may_pass_the_cap() -> None:
    # A cap on a percent reward limits the TL amount, not the rate: no conflict to report.
    CampaignSeed.model_validate(campaign(tiers=[{"min_spend": 1000, "value": 20}]))


# "1.500 TL'ye 2 taksit, 3.000'e 3, 6.000'e 6", read from a real campaign page.
INSTALLMENTS_FIRST_STEP: dict[str, Any] = {
    "reward": None,
    "max_reward": None,
    "installments": 2,
    "min_spend": {"amount": 1500, "per_transaction": True},
}


def test_installment_tiers_are_accepted() -> None:
    tiers = [{"min_spend": 3000, "installments": 3}, {"min_spend": 6000, "installments": 6}]
    parsed = CampaignSeed.model_validate(campaign(**INSTALLMENTS_FIRST_STEP, tiers=tiers))

    assert [(tier.min_spend, tier.installments) for tier in parsed.tiers] == [
        (Decimal("3000"), 3),
        (Decimal("6000"), 6),
    ]


def test_tier_may_raise_one_benefit_and_keep_the_other() -> None:
    # Reward and installments: the reward rises, the installments stay.
    CampaignSeed.model_validate(
        campaign(
            **FIXED_FIRST_STEP,
            installments=3,
            tiers=[{"min_spend": 5000, "value": 500, "installments": 3}],
        )
    )


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param(
            {"tiers": [{"min_spend": 3000, "installments": 2}]},
            "give more than the last",
            id="same-installments",
        ),
        pytest.param(
            {
                "tiers": [
                    {"min_spend": 3000, "installments": 3},
                    {"min_spend": 6000, "installments": 2},
                ]
            },
            "give more than the last",
            id="fewer-installments",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 3000, "value": 100}]},
            "has a value exactly when the campaign has a reward",
            id="value-without-reward",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 3000}]},
            "has installments exactly when the campaign does",
            id="step-drops-installments",
        ),
        pytest.param(
            {"tiers": [{"min_spend": 3000, "installments": 37}]},
            "less than or equal to 36",
            id="too-many",
        ),
    ],
)
def test_invalid_installment_tiers_are_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        CampaignSeed.model_validate(campaign(**(INSTALLMENTS_FIRST_STEP | overrides)))


def test_reward_tier_cannot_add_installments() -> None:
    with pytest.raises(ValidationError, match="has installments exactly when the campaign does"):
        CampaignSeed.model_validate(
            campaign(
                **FIXED_FIRST_STEP, tiers=[{"min_spend": 5000, "value": 500, "installments": 3}]
            )
        )


def test_reward_tier_cannot_lower_installments() -> None:
    with pytest.raises(ValidationError, match="give more than the last"):
        CampaignSeed.model_validate(
            campaign(
                **FIXED_FIRST_STEP,
                installments=6,
                tiers=[{"min_spend": 5000, "value": 500, "installments": 3}],
            )
        )


# ---------------------------------------------------------------- references between files


def test_valid_seed_is_accepted() -> None:
    SeedData.model_validate(seed())


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        pytest.param(
            {"campaigns": [campaign(bank="Unknown Bank")]}, "unknown bank", id="unknown-bank"
        ),
        pytest.param(
            {"campaigns": [campaign(merchant="Unknown Market")]},
            "unknown merchant",
            id="unknown-merchant",
        ),
        pytest.param(
            {"campaigns": [campaign(merchant=None, category="Unknown")]},
            "unknown category",
            id="unknown-category",
        ),
        pytest.param(
            {"campaigns": [campaign(cards=["Card Of Another Bank"])]},
            "not a card of Test Bank",
            id="card-of-another-bank",
        ),
        pytest.param(
            {"campaigns": [campaign(cards={"all_except": ["Typo Card"]})]},
            "not a card of Test Bank",
            id="unknown-excluded-card",
        ),
        pytest.param(
            {
                "banks": [
                    {"name": "Test Bank", "cards": ["Test Card"]},
                    {"name": "Test Bank", "cards": ["Other Card"]},
                ]
            },
            "bank defined twice",
            id="duplicate-bank",
        ),
        pytest.param(
            {
                "categories": [
                    {"name": "Groceries", "merchants": ["Test Market"]},
                    {"name": "Clothing", "merchants": ["Test Market"]},
                ]
            },
            "merchant defined twice",
            id="merchant-in-two-categories",
        ),
        pytest.param(
            {"banks": [{"name": "Test Bank", "cards": ["Test Card", "Test Card"]}]},
            "card listed twice",
            id="duplicate-card",
        ),
    ],
)
def test_broken_reference_is_rejected(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        SeedData.model_validate(seed(**overrides))


# ---------------------------------------------------------------- files


def write_seed_dir(directory: Path, campaigns: str) -> Path:
    (directory / "banks.yaml").write_text(
        "- name: Test Bank\n  cards: [Test Card]\n", encoding="utf-8"
    )
    (directory / "categories.yaml").write_text(
        "- name: Groceries\n  merchants: [Test Market]\n", encoding="utf-8"
    )
    (directory / "campaigns.yaml").write_text(campaigns, encoding="utf-8")
    return directory


def test_empty_file_means_no_entries(tmp_path: Path) -> None:
    data = read_seed_dir(write_seed_dir(tmp_path, ""))

    assert data.campaigns == []


def test_file_that_is_not_a_list_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"campaigns\.yaml: expected a list"):
        read_seed_dir(write_seed_dir(tmp_path, "bank: Test Bank\n"))


def test_yaml_cannot_construct_python_objects(tmp_path: Path) -> None:
    # The classic YAML attack: a tag that makes an unsafe loader call a Python function.
    payload = "- !!python/object/apply:os.system ['echo pwned']\n"

    with pytest.raises(yaml.constructor.ConstructorError):
        read_seed_dir(write_seed_dir(tmp_path, payload))


def test_repository_seed_files_are_valid() -> None:
    # Checks that backend/seed/*.yaml are well-formed, not what they contain: the campaigns
    # in it expire, and no test depends on them.
    read_seed_dir()
