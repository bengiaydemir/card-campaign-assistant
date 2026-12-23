"""A deterministic parser with plain rules: no model, no network.

Used by the tests and CI, and in development without a model running. It understands only
simple texts ("Migros'ta 1.200 TL", "online 3 bin TL ayakkabı"); anything else comes back
with missing fields, exactly as a model that did not understand would answer.
"""

import re
from decimal import Decimal
from typing import Literal

from pydantic import ValidationError

from app.llm.names import named_in, turkish_lower
from app.llm.types import CatalogNames, ParsedPurchase, ParserError

# "1.200", "1200", "1.200,50", "3 bin", followed by TL / lira / ₺.
_AMOUNT = re.compile(
    r"(?P<number>\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<kurus>\d{1,2}))?\s*(?P<bin>bin)?\s*(?:tl|lira|₺)",
    re.IGNORECASE,
)
_ONLINE = ("online", "internetten", "internet", "web", "uygulama")
_IN_STORE = ("mağaza", "magaza", "dükkan", "şube", "yerinde")


class MockParser:
    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        lowered = turkish_lower(text)
        category = _first_name_in(lowered, catalog.categories)
        # Words that name the category name nothing else: in "Service Groceries için", the
        # "Service" is not the first word of a merchant called "Service Market".
        rest = lowered.replace(turkish_lower(category), " ") if category else lowered
        try:
            return ParsedPurchase(
                amount=_amount(text),
                channel=_channel(lowered),
                merchant=_merchant(rest, catalog.merchants),
                category=category,
            )
        except ValidationError as error:  # e.g. an amount beyond a request's limits
            raise ParserError("the answer is not a valid purchase") from error


def _amount(text: str) -> Decimal | None:
    match = _AMOUNT.search(text)
    if match is None:
        return None
    amount = Decimal(match["number"].replace(".", ""))
    if match["kurus"]:
        amount += Decimal(match["kurus"].ljust(2, "0")) / 100
    if match["bin"]:
        amount *= 1000
    return amount


def _channel(lowered: str) -> Literal["online", "in_store"] | None:
    online = any(word in lowered for word in _ONLINE)
    in_store = any(word in lowered for word in _IN_STORE)
    if online == in_store:  # neither, or both: not decided by the text
        return None
    return "online" if online else "in_store"


def _merchant(text: str, names: list[str]) -> str | None:
    """The full name if the text has one, else a name whose first word the text has:
    people write "Amazon'dan", not "Amazon.com.tr'den". The same rule as the grounding
    check, so a merchant found here is never dropped there. Categories keep the full-name
    rule: by first word, "online 3 bin TL ayakkabı" would be "Online Alışveriş"."""
    full = _first_name_in(turkish_lower(text), names)
    if full is not None:
        return full
    return next(
        (name for name in sorted(names, key=len, reverse=True) if named_in(name, text)), None
    )


def _first_name_in(lowered: str, names: list[str]) -> str | None:
    # Longest first, so "Online Alışveriş" wins over a shorter name inside it.
    for name in sorted(names, key=len, reverse=True):
        if turkish_lower(name) in lowered:
            return name
    return None
