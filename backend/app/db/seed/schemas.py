"""Validation of the seed files, before anything touches the database.

The database constraints remain the last line of defence. These models catch the same
mistakes earlier, and with a message that points at the file and the entry
(``campaigns.3.reward.value``), plus the ones the database cannot see in one row: a name
that is used but never defined, or a card that belongs to another bank.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from itertools import pairwise
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models import Channel, Payout, RewardCalc

# backend/seed, next to the app package.
DEFAULT_SEED_DIR = Path(__file__).resolve().parents[3] / "seed"

# Lengths and bounds mirror the database columns and CHECK constraints (app/models).
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Money = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
# Only https, and no whitespace: the app shows it as a link.
SourceUrl = Annotated[str, StringConstraints(max_length=500, pattern=r"^https://\S+$")]
# Total installments at the cash price; 1 would be paying in full.
Installments = Annotated[int, Field(ge=2, le=36)]


def _duplicates(names: Iterable[str]) -> list[str]:
    return sorted(name for name, count in Counter(names).items() if count > 1)


class SeedModel(BaseModel):
    # A misspelt key ("max_rewards") is an error, not a silently ignored field.
    model_config = ConfigDict(extra="forbid", frozen=True)


class BankSeed(SeedModel):
    name: Name
    cards: list[Name] = Field(min_length=1)

    @model_validator(mode="after")
    def cards_are_unique(self) -> Self:
        if duplicates := _duplicates(self.cards):
            raise ValueError(f"card listed twice: {duplicates}")
        return self


class CategorySeed(SeedModel):
    name: Name
    merchants: list[Name]


class RewardSeed(SeedModel):
    calc: RewardCalc
    payout: Payout
    value: Money

    @model_validator(mode="after")
    def percent_at_most_100(self) -> Self:
        if self.calc is RewardCalc.PERCENT and self.value > 100:
            raise ValueError("a percent reward cannot be above 100")
        return self


class MinSpendSeed(SeedModel):
    amount: Money
    # True: one transaction must reach the amount ("tek seferde"); False: spending adds up.
    per_transaction: bool


class TierSeed(SeedModel):
    """A higher step of a tiered campaign: spending min_spend earns value (a % or TL, as the
    campaign's reward.calc says), installments, or both: the same kinds as its campaign."""

    min_spend: Money
    value: Money | None = None
    installments: Installments | None = None


class AllExceptSeed(SeedModel):
    all_except: list[Name] = Field(min_length=1)


# Which of its bank's cards a campaign is valid on: named ones, all, or all but some.
CardSelection = list[Name] | Literal["all"] | AllExceptSeed


class CampaignSeed(SeedModel):
    bank: Name
    title: Title
    merchant: Name | None = None
    category: Name | None = None
    # At least one of the two: a reward, interest-free installments ("peşin 6 taksit"), or both.
    reward: RewardSeed | None = None
    installments: Installments | None = None
    min_spend: MinSpendSeed | None = None
    # The steps above the first one; reward, installments and min_spend are the first step.
    tiers: list[TierSeed] = Field(default_factory=list)
    max_reward: Money | None = None
    channel: Channel
    starts_at: date
    ends_at: date
    requires_enrollment: bool
    cards: CardSelection
    source_url: SourceUrl

    @model_validator(mode="after")
    def check_rules(self) -> Self:
        if (self.merchant is None) == (self.category is None):
            raise ValueError("give exactly one of merchant or category")
        if self.ends_at < self.starts_at:
            raise ValueError("ends_at is before starts_at")
        if isinstance(self.cards, list) and not self.cards:
            raise ValueError("cards is empty: list at least one card, or use 'all'")
        if self.reward is None and self.installments is None:
            raise ValueError("give a reward, installments or both")
        if self.reward is None and self.max_reward is not None:
            raise ValueError("max_reward needs a reward")
        if self.tiers:
            self._check_tiers()
        return self

    def _check_tiers(self) -> None:
        # The database stores each step in its own row and cannot compare them: these
        # rules live here, on the only path that writes tiers.
        if self.min_spend is None:
            raise ValueError("tiers need a min_spend: it is the first step")
        reward = self.reward
        # A step gives the kinds of benefit its campaign gives, no more and no fewer: a missing
        # one would read as "the step drops it", an extra one has no first step to start from.
        for tier in self.tiers:
            if (tier.value is None) != (reward is None):
                raise ValueError("a tier has a value exactly when the campaign has a reward")
            if (tier.installments is None) != (self.installments is None):
                raise ValueError("a tier has installments exactly when the campaign does")

        first = TierSeed(
            min_spend=self.min_spend.amount,
            value=reward.value if reward else None,
            installments=self.installments,
        )
        steps = [first, *self.tiers]
        for lower, step in pairwise(steps):
            if step.min_spend <= lower.min_spend:
                raise ValueError("each tier must need more spending than the last")
            # Each step gives at least as much of every benefit, and more of one.
            gains = [
                (new, old)
                for new, old in ((step.value, lower.value), (step.installments, lower.installments))
                if new is not None and old is not None
            ]
            if any(new < old for new, old in gains) or all(new == old for new, old in gains):
                raise ValueError("each tier must give more than the last")

        top = steps[-1].value
        if reward is None or top is None:
            return
        if reward.calc is RewardCalc.PERCENT and top > 100:
            raise ValueError("a percent reward cannot be above 100")
        if (
            reward.calc is RewardCalc.FIXED
            and self.max_reward is not None
            and self.max_reward < top
        ):
            raise ValueError("max_reward is below the top tier, which could then never be paid")

    def card_names(self) -> list[str]:
        """The card names this entry mentions (included or excluded)."""
        if isinstance(self.cards, list):
            return self.cards
        if isinstance(self.cards, AllExceptSeed):
            return self.cards.all_except
        return []


class SeedData(SeedModel):
    banks: list[BankSeed]
    categories: list[CategorySeed]
    campaigns: list[CampaignSeed]

    @model_validator(mode="after")
    def references_resolve(self) -> Self:
        # Names are the keys the files use instead of ids, so each must be unique
        # (merchants across all categories: the database column is unique) and defined.
        merchants = [m for category in self.categories for m in category.merchants]
        for kind, names in (
            ("bank", [bank.name for bank in self.banks]),
            ("category", [category.name for category in self.categories]),
            ("merchant", merchants),
        ):
            if duplicates := _duplicates(names):
                raise ValueError(f"{kind} defined twice: {duplicates}")

        cards_by_bank = {bank.name: set(bank.cards) for bank in self.banks}
        categories = {category.name for category in self.categories}
        problems: list[str] = []
        for i, campaign in enumerate(self.campaigns):
            where = f"campaigns.{i} ({campaign.title!r})"
            bank_cards = cards_by_bank.get(campaign.bank)
            if bank_cards is None:
                problems.append(f"{where}: unknown bank {campaign.bank!r}")
                continue
            if campaign.merchant is not None and campaign.merchant not in merchants:
                problems.append(f"{where}: unknown merchant {campaign.merchant!r}")
            if campaign.category is not None and campaign.category not in categories:
                problems.append(f"{where}: unknown category {campaign.category!r}")
            if unknown := sorted(set(campaign.card_names()) - bank_cards):
                problems.append(f"{where}: not a card of {campaign.bank}: {unknown}")
        if problems:
            raise ValueError("; ".join(problems))
        return self


def _read_list(path: Path) -> list[Any]:
    # safe_load builds only plain data (dicts, lists, strings, numbers, dates): a seed file
    # can never make the loader construct an arbitrary Python object.
    with path.open(encoding="utf-8") as file:
        content = yaml.safe_load(file)
    if content is None:
        return []
    if not isinstance(content, list):
        raise ValueError(f"{path.name}: expected a list of entries at the top level")
    return content


def read_seed_dir(directory: Path = DEFAULT_SEED_DIR) -> SeedData:
    """Read and validate banks.yaml, categories.yaml and campaigns.yaml from a directory."""
    return SeedData.model_validate(
        {
            "banks": _read_list(directory / "banks.yaml"),
            "categories": _read_list(directory / "categories.yaml"),
            "campaigns": _read_list(directory / "campaigns.yaml"),
        }
    )
