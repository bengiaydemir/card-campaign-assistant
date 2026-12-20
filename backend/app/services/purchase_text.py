"""From what a parser understood to the requests the recommendation engine already serves.

This is the trust boundary for model output: a ParsedPurchase is untrusted, and nothing in
it reaches the engine until it has passed here. Names must match the catalog exactly (a
model cannot invent a merchant), the amount must fit a request's limits, and a missing
answer is an error rather than a guess.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal, get_args

from app.llm.mock import turkish_lower
from app.llm.types import CatalogNames, ParsedPurchase
from app.schemas.recommendation import RecommendationRequest

Channel = Literal["online", "in_store"]


@dataclass(frozen=True)
class Catalog:
    """Category and merchant names with their ids, read from the database."""

    categories: Mapping[str, int]
    merchants: Mapping[str, int]

    def names(self) -> CatalogNames:
        return CatalogNames(categories=sorted(self.categories), merchants=sorted(self.merchants))


class NotUnderstoodError(Exception):
    """The text did not say something a recommendation needs."""

    def __init__(self, field: Literal["amount", "target"]) -> None:
        super().__init__(field)
        self.field = field


def named_in(name: str, text: str) -> bool:
    """Whether the first word of ``name`` starts a word of ``text``, with Turkish case
    rules: "Shell Recharge" is named in "Shell'de şarj", "Amazon.com.tr" in "Amazon'dan"."""
    first_word = re.split(r"[\W_]+", turkish_lower(name), maxsplit=1)[0]
    return (
        bool(first_word)
        and re.search(rf"(?<!\w){re.escape(first_word)}", turkish_lower(text)) is not None
    )


def ground(parsed: ParsedPurchase, text: str) -> ParsedPurchase:
    """Drop a merchant the text does not name.

    A small model asked about "markette 1.200 TL" answered with a real catalog merchant (a
    shoe store) the text never mentions: the catalog check cannot catch that, since the name
    exists. A merchant must be grounded in what the user wrote; a category may be inferred
    ("spor ayakkabı" is Giyim), so it is left alone.
    """
    if parsed.merchant is not None and not named_in(parsed.merchant, text):
        return parsed.model_copy(update={"merchant": None})
    return parsed


def resolve(
    parsed: ParsedPurchase, catalog: Catalog, on: date | None = None
) -> list[RecommendationRequest]:
    """One request per channel to compare: the one the text names, or both when it names
    none, so no online-only or in-store-only campaign is missed."""
    if parsed.amount is None:
        raise NotUnderstoodError("amount")
    # A merchant is the more precise answer; its category is then read from the database,
    # as for any request. Names outside the catalog count as not understood.
    merchant_id = catalog.merchants.get(parsed.merchant) if parsed.merchant else None
    category_id = catalog.categories.get(parsed.category) if parsed.category else None
    if merchant_id is None and category_id is None:
        raise NotUnderstoodError("target")
    channels: tuple[Channel, ...] = (parsed.channel,) if parsed.channel else get_args(Channel)
    return [
        RecommendationRequest(
            amount=parsed.amount,
            on=on,
            channel=channel,
            merchant_id=merchant_id,
            category_id=None if merchant_id is not None else category_id,
        )
        for channel in channels
    ]
