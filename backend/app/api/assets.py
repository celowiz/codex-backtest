"""Asset ingestion API endpoints."""

from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_market_data_repository, get_yahoo_market_data_service
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.session import get_db
from app.services.yahoo_market_data_service import YahooMarketDataService

router = APIRouter(tags=["assets"])
logger = logging.getLogger(__name__)


class AssetSyncResponse(BaseModel):
    """Response payload for sync endpoint."""

    symbol: str
    rows_inserted: int
    last_date: str | None


@router.post("/assets/{symbol}/sync", response_model=AssetSyncResponse, status_code=status.HTTP_200_OK)
def sync_asset(
    symbol: str,
    db: Session = Depends(get_db),
    repository: MarketDataRepository = Depends(get_market_data_repository),
    yahoo_service: YahooMarketDataService = Depends(get_yahoo_market_data_service),
) -> AssetSyncResponse:
    """Fetch new Yahoo rows and persist them incrementally for a symbol."""
    normalized_symbol = symbol.strip().upper()
    logger.info("asset_sync_request symbol=%s", normalized_symbol)

    try:
        rows_inserted = yahoo_service.sync_symbol(normalized_symbol)
        db.commit()
        logger.info("asset_sync_success symbol=%s rows_inserted=%s", normalized_symbol, rows_inserted)
    except (SQLAlchemyError, ValueError, RuntimeError) as exc:
        db.rollback()
        logger.exception("asset_sync_failed symbol=%s", normalized_symbol)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to sync symbol {normalized_symbol}: {exc}",
        ) from exc

    latest_date = repository.get_latest_price_date(normalized_symbol)

    # TODO: Move sync orchestration into Celery background tasks for long-running symbols.
    return AssetSyncResponse(
        symbol=normalized_symbol,
        rows_inserted=rows_inserted,
        last_date=latest_date.isoformat() if latest_date is not None else None,
    )
