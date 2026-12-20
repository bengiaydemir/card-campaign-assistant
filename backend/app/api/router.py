from fastapi import APIRouter

from app.api.routes import auth, catalog, health, me, recommendations

api_router = APIRouter()
api_router.include_router(health.router)

# Business endpoints are versioned, so a breaking change can ship as /api/v2 next to v1.
# Health stays unversioned: orchestrators probe a fixed path.
v1_router = APIRouter(prefix="/api/v1")
v1_router.include_router(auth.router)
v1_router.include_router(catalog.router)
v1_router.include_router(me.router)
v1_router.include_router(recommendations.router)
api_router.include_router(v1_router)
