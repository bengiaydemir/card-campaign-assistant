"""Request and response bodies of the recommendation endpoint.

Every limit here is enforced before the request reaches the database or the engine, so a
malformed or oversized body costs one validation error, not a query.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.engine.enums import Payout

# Ids are PostgreSQL integer (int4) columns: a larger number would fail inside the driver
# as a 500, so it is refused here as a 422 instead.
DbId = Annotated[int, Field(gt=0, le=2_147_483_647)]

# Up to 99,999,999.99 TL, in kuruş at most: a purchase is never larger, and a fixed scale
# keeps the reward arithmetic exact.
Amount = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]


class RecommendationRequest(BaseModel):
    """What is being bought. The cards compared are the signed-in user's own, never a list
    from the request."""

    # A typo in a field name is an error, not a silently ignored filter.
    model_config = ConfigDict(extra="forbid")

    amount: Amount
    # Omitted: today, in Türkiye (the date campaigns are announced in).
    on: date | None = None
    # "any" describes campaigns only: a purchase happens either online or in a store.
    # Plain strings, so a refusal names the values a client can send, not Python enums.
    channel: Literal["online", "in_store"]
    # Exactly one: a merchant ("Migros"), or only a category ("a market"). With a merchant
    # the category is looked up in the database, never taken from the client, so the two can
    # never disagree.
    merchant_id: DbId | None = None
    category_id: DbId | None = None

    @model_validator(mode="after")
    def _one_target(self) -> Self:
        if (self.merchant_id is None) == (self.category_id is None):
            raise ValueError("give exactly one of merchant_id or category_id")
        return self


class CampaignOffer(BaseModel):
    """A campaign paid with one of the user's cards. Money is serialized as a string
    ("12.50"), so no client turns it into a float."""

    campaign_id: int
    bank: str
    title: str
    card_id: int
    # Both null when the campaign only gives installments.
    reward: Decimal | None
    payout: Payout | None
    # Interest-free installments at the cash price ("peşin 6 taksit"); null for none.
    installments: int | None
    # Points are not cash: they cannot be withdrawn, are spent only at member merchants and
    # expire. A client must say so next to the amount.
    paid_in_points: bool
    # The user must join the campaign (SMS, app) before the purchase, or earns nothing.
    requires_enrollment: bool
    ends_at: date
    # Where the user can read the full terms.
    source_url: str


class NearMissOffer(CampaignOffer):
    """A campaign the purchase would reach with a little more spending; reward and
    installments are what a purchase of exactly that amount gets."""

    shortfall: Decimal


class RecommendationResponse(BaseModel):
    # Best first.
    offers: list[CampaignOffer]
    near_misses: list[NearMissOffer]


# ---------------------------------------------------------------- free text


class TextRecommendationRequest(BaseModel):
    """A purchase described in words ("Migros'tan 1.200 TL'lik alışveriş")."""

    model_config = ConfigDict(extra="forbid")

    # Short on purpose: a purchase fits in a sentence, and every character goes to the model
    # (cost, latency, and room for injected instructions).
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    on: date | None = None


class Understood(BaseModel):
    """What the text was read as, so the user can see a misreading and rephrase."""

    amount: Decimal
    # Null when the text named no channel: both were compared.
    channel: Literal["online", "in_store"] | None
    merchant: str | None
    category: str | None


class ChannelRecommendation(RecommendationResponse):
    channel: Literal["online", "in_store"]


class TextRecommendationResponse(BaseModel):
    understood: Understood
    # One entry per channel compared: the one the text named, or both.
    results: list[ChannelRecommendation]
