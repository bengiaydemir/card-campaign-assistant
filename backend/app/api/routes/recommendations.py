"""Which of the user's cards to pay with, and which campaigns a little more spending
would unlock."""

import logging
from typing import NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError

from app.api.deps import CurrentUserDep, ParserDep, SessionDep, limit_per_user
from app.core.audit import audit
from app.llm.types import ParserError
from app.schemas.recommendation import (
    RecommendationRequest,
    RecommendationResponse,
    TextRecommendationRequest,
    TextRecommendationResponse,
)
from app.services.purchase_text import NotUnderstoodError
from app.services.recommendation import UnknownMerchantError, recommendations
from app.services.text_recommendation import recommend_from_text

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/recommendations", tags=["recommendations"])

# Fixed messages: they never echo the text, the model's answer or a provider error.
_NOT_UNDERSTOOD = {
    "amount": "no amount found in the text",
    "target": "no merchant or category from the catalog found in the text",
}


def _field_error(error_type: str, field: str, message: str) -> NoReturn:
    # A 422 shaped like every other validation error, so a client shows it under the field.
    raise RequestValidationError([{"type": error_type, "loc": ("body", field), "msg": message}])


@router.post(
    "",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_per_user("recommendations"))],
)
async def recommend(
    body: RecommendationRequest, user: CurrentUserDep, session: SessionDep
) -> RecommendationResponse:
    try:
        return await recommendations(session, body, user.id)
    except UnknownMerchantError:
        _field_error("unknown_merchant", "merchant_id", "unknown merchant")


@router.post("/text", dependencies=[Depends(limit_per_user("text"))])
async def recommend_from_words(
    body: TextRecommendationRequest,
    request: Request,
    user: CurrentUserDep,
    session: SessionDep,
    parser: ParserDep,
) -> TextRecommendationResponse:
    """Like POST /recommendations, with the purchase described in words. The response says
    how the text was read. The text itself is never logged: it may hold personal data."""
    try:
        result = await recommend_from_text(session, parser, body, user.id)
    except NotUnderstoodError as error:
        audit("text_parsed", "not_understood", request, user_id=user.id, missing=error.field)
        _field_error("not_understood", "text", _NOT_UNDERSTOOD[error.field])
    except ParserError:
        audit("text_parsed", "unavailable", request, user_id=user.id)
        # The cause (timeout, model missing, invalid answer) goes to the server log only.
        logger.warning("Purchase parser failed", exc_info=True)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "the text service is unavailable"
        ) from None
    audit("text_parsed", "understood", request, user_id=user.id)
    return result
