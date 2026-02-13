"""Healthcheck API endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.infrastructure.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health", summary="Service healthcheck")
def health_check(_: Session = Depends(get_db)) -> dict[str, str]:
    """Return a simple health response for liveness checks."""
    return {"status": "ok"}
