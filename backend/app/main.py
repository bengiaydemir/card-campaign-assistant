"""Application factory.

Run with ``uvicorn --factory app.main:create_app``. A factory (instead of a module-level
``app``) means importing this module has no side effects, and tests can create apps with
custom settings.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimits
from app.core.security_headers import SecurityHeadersMiddleware
from app.db.session import create_engine, create_sessionmaker
from app.llm.factory import create_parser


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    # Close pooled DB connections and the model service client on shutdown.
    await app.state.engine.dispose()
    if app.state.llm_client is not None:
        await app.state.llm_client.aclose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Fail at startup, not at the first login, when the token key is missing.
    settings.jwt_signing_key()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        # Interactive docs are handy in development but not exposed in production.
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )

    app.state.settings = settings
    app.state.engine = create_engine(settings)
    app.state.sessionmaker = create_sessionmaker(app.state.engine)
    app.state.rate_limits = RateLimits()
    app.state.parser, app.state.llm_client = create_parser(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        # No cookies or HTTP auth cross-origin: the JWT travels in the Authorization header,
        # which needs only allow_headers. Least privilege; revisit if auth moves to cookies.
        allow_credentials=False,
        # Only the methods some endpoint uses.
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    # Added last so it is the outermost user middleware: headers are set on every response,
    # including CORS preflights and 4xx errors. (Unhandled 500s are produced by Starlette's
    # ServerErrorMiddleware outside this stack; their body is a fixed generic JSON message.)
    app.add_middleware(SecurityHeadersMiddleware, hsts=settings.is_production)
    register_exception_handlers(app)
    app.include_router(api_router)
    return app
