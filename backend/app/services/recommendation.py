"""Answer a recommendation request: load the campaigns that may match, let the engine rank
the user's cards, and shape the result for the API."""

from datetime import date, datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.enums import Channel
from app.engine.ranking import NearMiss, Offer, recommend
from app.engine.types import Purchase
from app.models import Merchant
from app.repositories.campaigns import campaigns_for
from app.repositories.user_cards import card_ids_of
from app.schemas.recommendation import (
    CampaignOffer,
    NearMissOffer,
    RecommendationRequest,
    RecommendationResponse,
)

# Campaign dates are Turkish calendar days: at 01:00 in Istanbul it is already the next day,
# while UTC is still on the previous one.
TURKEY = ZoneInfo("Europe/Istanbul")


class UnknownMerchantError(LookupError):
    """The request names a merchant that is not in the database."""


def today_in_turkey() -> date:
    return datetime.now(TURKEY).date()


async def recommendations(
    session: AsyncSession,
    request: RecommendationRequest,
    user_id: int,
    today: date | None = None,
) -> RecommendationResponse:
    """The best ways to pay with the cards ``user_id`` carries; none carried, none found."""
    purchase = await _purchase(session, request, today or today_in_turkey())
    card_ids = await card_ids_of(session, user_id)
    if not card_ids:
        return RecommendationResponse(offers=[], near_misses=[])
    campaigns = await campaigns_for(session, purchase)
    result = recommend(purchase, campaigns, card_ids)
    return RecommendationResponse(
        offers=[_offer(offer) for offer in result.offers],
        near_misses=[_near_miss(near_miss) for near_miss in result.near_misses],
    )


async def _purchase(session: AsyncSession, request: RecommendationRequest, today: date) -> Purchase:
    if request.merchant_id is not None:
        # The category always comes from the merchant's row, never from the client.
        found = await session.scalar(
            select(Merchant.category_id).where(Merchant.id == request.merchant_id)
        )
        if found is None:
            raise UnknownMerchantError(request.merchant_id)
        category_id = found
    elif request.category_id is not None:
        category_id = request.category_id
    else:  # pragma: no cover - the schema refuses a request without a target
        raise ValueError("a purchase needs a merchant or a category")
    return Purchase(
        amount=request.amount,
        on=request.on or today,
        channel=Channel(request.channel),
        category_id=category_id,
        merchant_id=request.merchant_id,
    )


def _offer(offer: Offer) -> CampaignOffer:
    campaign = offer.campaign
    return CampaignOffer(
        campaign_id=campaign.id,
        bank=campaign.bank,
        title=campaign.title,
        card_id=offer.card_id,
        reward=offer.reward,
        payout=campaign.payout,
        installments=offer.installments,
        paid_in_points=campaign.paid_in_points,
        requires_enrollment=campaign.requires_enrollment,
        ends_at=campaign.ends_at,
        source_url=campaign.source_url,
    )


def _near_miss(near_miss: NearMiss) -> NearMissOffer:
    campaign = near_miss.campaign
    return NearMissOffer(
        campaign_id=campaign.id,
        bank=campaign.bank,
        title=campaign.title,
        card_id=near_miss.card_id,
        reward=near_miss.reward,
        payout=campaign.payout,
        installments=near_miss.installments,
        paid_in_points=campaign.paid_in_points,
        requires_enrollment=campaign.requires_enrollment,
        ends_at=campaign.ends_at,
        source_url=campaign.source_url,
        shortfall=near_miss.shortfall,
    )
