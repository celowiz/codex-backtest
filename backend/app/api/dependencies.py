"""FastAPI dependency providers."""

from __future__ import annotations

from typing import Annotated

from celery import Celery
from fastapi import Depends
from fastapi import Header, HTTPException, status
from sqlalchemy.orm import Session

from app.async_jobs.celery_app import celery_app
from app.core.config import Settings, get_settings
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.session import get_db
from app.infrastructure.repositories import SQLMarketDataRepository
from app.services.bcb_sgs_service import BcbSgsService
from app.services.yahoo_market_data_service import YahooMarketDataService


def get_market_data_repository(db: Session = Depends(get_db)) -> MarketDataRepository:
    """Provide market data repository implementation."""
    return SQLMarketDataRepository(db)


def get_yahoo_market_data_service(
    repository: MarketDataRepository = Depends(get_market_data_repository),
) -> YahooMarketDataService:
    """Provide Yahoo market data service."""
    return YahooMarketDataService(repository)


def get_bcb_sgs_service(
    settings: Settings = Depends(get_settings),
    repository: MarketDataRepository = Depends(get_market_data_repository),
) -> BcbSgsService:
    """Provide Banco Central SGS data service."""
    return BcbSgsService(
        repository,
        base_url=settings.bcb_sgs_base_url,
        cdi_series_id=settings.bcb_sgs_cdi_series_id,
    )


def get_celery_app() -> Celery:
    """Provide a configured Celery application instance."""
    return celery_app


def require_jobs_api_key(
    settings: Settings = Depends(get_settings),
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Enforce optional API key for async jobs and optimization endpoints."""
    if settings.jobs_api_key is None:
        return
    if x_api_key != settings.jobs_api_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key")
