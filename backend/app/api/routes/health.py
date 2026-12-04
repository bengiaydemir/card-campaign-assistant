"""Health endpoints, split the way orchestrators (Docker, Kubernetes) expect.

* ``/health``       liveness: the process is up. Never touches dependencies, so a DB
                    outage does not get a healthy API container restarted.
* ``/health/ready`` readiness: the app can serve real traffic (database reachable).
"""

from fastapi import APIRouter, Response, status

from app.api.deps import SessionDep
from app.schemas.health import LivenessResponse, ReadinessResponse
from app.services.health import is_database_available

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def liveness() -> LivenessResponse:
    return LivenessResponse()


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadinessResponse}},
)
async def readiness(session: SessionDep, response: Response) -> ReadinessResponse:
    if await is_database_available(session):
        return ReadinessResponse(status="ok", database="ok")
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(status="unavailable", database="unavailable")
