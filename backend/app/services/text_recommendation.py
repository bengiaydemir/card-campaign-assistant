"""Answer a purchase described in words: read it with the parser, check what came back,
then run the ordinary recommendation for each channel to compare."""

from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.llm.types import PurchaseParser
from app.repositories import catalog as catalog_repository
from app.schemas.recommendation import (
    ChannelRecommendation,
    TextRecommendationRequest,
    TextRecommendationResponse,
    Understood,
)
from app.services.purchase_text import Catalog, ground, resolve
from app.services.recommendation import recommendations


async def load_catalog(session: AsyncSession) -> Catalog:
    categories = await catalog_repository.categories(session)
    merchants = await catalog_repository.merchants(session)
    return Catalog(
        categories={category.name: category.id for category in categories},
        merchants={merchant.name: merchant.id for merchant in merchants},
    )


async def recommend_from_text(
    session: AsyncSession,
    parser: PurchaseParser,
    request: TextRecommendationRequest,
    user_id: int,
    today: date | None = None,
) -> TextRecommendationResponse:
    """Raises ParserError when the parser fails, NotUnderstoodError when the text lacks
    something a recommendation needs."""
    catalog = await load_catalog(session)
    # End the read-only transaction before the slow call: the connection goes back to the
    # pool while the model thinks (seconds on a CPU). Held instead, a few concurrent texts
    # would use up the pool and stall every endpoint, and a long answer would outlast the
    # app role's idle_in_transaction_session_timeout. Commit, not rollback: with
    # expire_on_commit=False the loaded user stays readable; a rollback would expire it.
    await session.commit()
    # Only the text and the catalog's names go to the parser: no user, no cards.
    parsed = ground(await parser.parse(request.text, catalog.names()), request.text)
    purchases = resolve(parsed, catalog, request.on)
    results = []
    for purchase in purchases:
        result = await recommendations(session, purchase, user_id, today)
        results.append(
            ChannelRecommendation(
                channel=purchase.channel, offers=result.offers, near_misses=result.near_misses
            )
        )
    # Report what was used: a name outside the catalog never shows up as understood.
    merchant = parsed.merchant if parsed.merchant in catalog.merchants else None
    category = (
        parsed.category if merchant is None and parsed.category in catalog.categories else None
    )
    return TextRecommendationResponse(
        understood=Understood(
            amount=purchases[0].amount, channel=parsed.channel, merchant=merchant, category=category
        ),
        results=results,
    )
