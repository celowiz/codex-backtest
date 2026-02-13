"""Strategy template management API endpoints."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.infrastructure.db.models import StrategyTemplateModel
from app.infrastructure.db.session import get_db
from app.strategies.registry import StrategyRegistry

router = APIRouter(tags=["strategies"])


class StrategyTemplatePayload(BaseModel):
    """Payload used to create or update a strategy template."""

    name: str = Field(min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    strategy: str = Field(min_length=1, max_length=64)
    parameters: dict[str, Any] = Field(default_factory=dict)


class StrategyTemplateResponse(StrategyTemplatePayload):
    """Persisted strategy template response."""

    id: int
    created_at: datetime
    updated_at: datetime


class StrategyCatalogResponse(BaseModel):
    """Registered strategy names supported by backend."""

    strategies: list[str]
    definitions: list[dict[str, Any]]


def _to_response(model: StrategyTemplateModel) -> StrategyTemplateResponse:
    return StrategyTemplateResponse(
        id=model.id,
        name=model.name,
        description=model.description,
        strategy=model.strategy,
        parameters=json.loads(model.parameters_json),
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


def _normalize_strategy_name(name: str) -> str:
    normalized = name.strip().lower()
    if not normalized:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Strategy is required")
    if normalized not in StrategyRegistry.available():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Strategy '{name}' is not registered. Available strategies: {', '.join(StrategyRegistry.available())}",
        )
    return normalized


def _validate_strategy_parameters(strategy_name: str, parameters: dict[str, Any]) -> dict[str, Any]:
    """Validate strategy parameters by constructing strategy instance."""
    try:
        StrategyRegistry.create(strategy_name, parameters)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return parameters


@router.get("/strategies/catalog", response_model=StrategyCatalogResponse)
def get_strategy_catalog() -> StrategyCatalogResponse:
    """Return registered backend strategy identifiers."""
    return StrategyCatalogResponse(strategies=StrategyRegistry.available(), definitions=StrategyRegistry.catalog())


@router.get("/strategies/templates", response_model=list[StrategyTemplateResponse])
def list_strategy_templates(db: Session = Depends(get_db)) -> list[StrategyTemplateResponse]:
    """List all strategy templates ordered by newest first."""
    rows = db.scalars(select(StrategyTemplateModel).order_by(StrategyTemplateModel.updated_at.desc())).all()
    return [_to_response(row) for row in rows]


@router.post("/strategies/templates", response_model=StrategyTemplateResponse, status_code=status.HTTP_201_CREATED)
def create_strategy_template(
    payload: StrategyTemplatePayload,
    db: Session = Depends(get_db),
) -> StrategyTemplateResponse:
    """Create and persist a strategy template."""
    normalized_name = payload.name.strip()
    if not normalized_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Template name is required")

    model = StrategyTemplateModel(
        name=normalized_name,
        description=payload.description.strip() if isinstance(payload.description, str) else None,
        strategy=_normalize_strategy_name(payload.strategy),
        parameters_json=json.dumps(_validate_strategy_parameters(payload.strategy, payload.parameters)),
    )

    try:
        db.add(model)
        db.commit()
        db.refresh(model)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Template '{normalized_name}' already exists",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create strategy template",
        ) from exc

    return _to_response(model)


@router.get("/strategies/templates/{template_id}", response_model=StrategyTemplateResponse)
def get_strategy_template(template_id: int, db: Session = Depends(get_db)) -> StrategyTemplateResponse:
    """Get a strategy template by identifier."""
    model = db.scalar(select(StrategyTemplateModel).where(StrategyTemplateModel.id == template_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Template {template_id} not found")
    return _to_response(model)


@router.put("/strategies/templates/{template_id}", response_model=StrategyTemplateResponse)
def update_strategy_template(
    template_id: int,
    payload: StrategyTemplatePayload,
    db: Session = Depends(get_db),
) -> StrategyTemplateResponse:
    """Update an existing strategy template."""
    model = db.scalar(select(StrategyTemplateModel).where(StrategyTemplateModel.id == template_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Template {template_id} not found")

    normalized_name = payload.name.strip()
    if not normalized_name:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Template name is required")

    model.name = normalized_name
    model.description = payload.description.strip() if isinstance(payload.description, str) else None
    model.strategy = _normalize_strategy_name(payload.strategy)
    model.parameters_json = json.dumps(_validate_strategy_parameters(payload.strategy, payload.parameters))

    try:
        db.add(model)
        db.commit()
        db.refresh(model)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Template '{normalized_name}' already exists",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to update template {template_id}",
        ) from exc

    return _to_response(model)


@router.delete("/strategies/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_strategy_template(template_id: int, db: Session = Depends(get_db)) -> None:
    """Delete a strategy template by identifier."""
    model = db.scalar(select(StrategyTemplateModel).where(StrategyTemplateModel.id == template_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Template {template_id} not found")

    try:
        db.delete(model)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to delete template {template_id}",
        ) from exc
