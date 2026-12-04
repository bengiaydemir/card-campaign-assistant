from fastapi import APIRouter

from app.api.routes import health

api_router = APIRouter()
api_router.include_router(health.router)
# Versioned business endpoints will be mounted under /api/v1 from Stage 1 on.
