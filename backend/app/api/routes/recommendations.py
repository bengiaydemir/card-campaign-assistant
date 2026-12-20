"""Which of the user's cards to pay with, and which campaigns a little more spending
would unlock."""

from fastapi import APIRouter, Depends, status
from fastapi.exceptions import RequestValidationError

from app.api.deps import CurrentUserDep, SessionDep, limit_recommendations_per_user
from app.schemas.recommendation import RecommendationRequest, RecommendationResponse
from app.services.recommendation import UnknownMerchantError, recommendations

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post(
    "",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(limit_recommendations_per_user)],
)
async def recommend(
    body: RecommendationRequest, user: CurrentUserDep, session: SessionDep
) -> RecommendationResponse:
    try:
        return await recommendations(session, body, user.id)
    except UnknownMerchantError:
        # A 422 shaped like every other validation error, so a client shows it under the
        # field. The message is fixed: it never echoes the input or database details.
        raise RequestValidationError(
            [
                {
                    "type": "unknown_merchant",
                    "loc": ("body", "merchant_id"),
                    "msg": "unknown merchant",
                }
            ]
        ) from None
