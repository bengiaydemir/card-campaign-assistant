"""The contract between the app and any purchase parser (a model or the mock)."""

from decimal import Decimal
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class ParsedPurchase(BaseModel):
    """What a parser understood from the text. Every field may be missing: the text decides,
    and the app, not the parser, decides what a missing field means.

    Untrusted: it comes from a model that read user text. It is validated here, then every
    name is checked against the catalog again before it is used (see ``resolve``).
    """

    model_config = ConfigDict(extra="forbid")

    # Up to 99,999,999.99 TL in kuruş, like a recommendation request.
    amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] | None = None
    channel: Literal["online", "in_store"] | None = None
    # Exact names from the catalog the parser was given.
    merchant: Annotated[str, Field(max_length=100)] | None = None
    category: Annotated[str, Field(max_length=100)] | None = None


class CatalogNames(BaseModel):
    """The names a parser may choose from: the only data, besides the user's text, that
    leaves the app. No user, card or account data is ever part of it."""

    categories: list[str]
    merchants: list[str]


class ParserError(Exception):
    """The parser could not produce an answer: the provider failed, timed out, or returned
    something that is not a valid ParsedPurchase. Never shown to the client as is."""


class PurchaseParser(Protocol):
    async def parse(self, text: str, catalog: CatalogNames) -> ParsedPurchase:
        """Read ``text``; raise ParserError if no valid answer comes back."""
        ...
