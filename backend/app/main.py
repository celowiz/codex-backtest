"""FastAPI application factory for the Quant Research Agent backend."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.assets import router as assets_router
from app.api.backtest import router as backtest_router
from app.api.health import router as health_router
from app.api.jobs import router as jobs_router
from app.api.strategies import router as strategies_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.infrastructure.db.session import init_db
from app.optimization.api_routes import router as optimization_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown events."""
    settings: Settings = get_settings()
    logger = logging.getLogger(__name__)
    logger.info(
        "application_startup env=%s database_backend=%s",
        settings.app_env,
        "sqlite" if settings.database_url.startswith("sqlite") else "non-sqlite",
    )
    init_db()

    # TODO: Initialize Redis cache clients for shared state and hot query caching.
    # TODO: Add multi-user tenancy boundaries and account isolation.
    # TODO: Add WebSocket managers for real-time signal streaming.
    # TODO: Add authentication and authorization middleware.
    yield
    logger.info("application_shutdown")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings: Settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Backend scaffold for quantitative research workflows.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(assets_router)
    app.include_router(backtest_router)
    app.include_router(health_router)
    app.include_router(jobs_router)
    app.include_router(strategies_router)
    app.include_router(optimization_router)
    return app


app = create_app()
