"""Optimization API endpoints backed by Optuna and async job execution."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from uuid import uuid4

import optuna
from celery import Celery
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_celery_app, require_jobs_api_key
from app.async_jobs.tasks import OPTIMIZE_TASK_NAME
from app.infrastructure.db.models import AsyncJobModel, OptimizationRunModel
from app.infrastructure.db.session import get_db
from app.optimization.optuna_runner import build_trial_visualization, list_trials
from app.optimization.study_models import (
    OptimizationCreateResponse,
    OptimizationRequest,
    OptimizationSummaryResponse,
    TrialListResponse,
    TrialVisualizationResponse,
)

router = APIRouter(tags=["optimization"], dependencies=[Depends(require_jobs_api_key)])


def _parse_json(payload: str | None) -> dict:
    """Parse persisted JSON text into dictionary payload."""
    if not payload:
        return {}
    return json.loads(payload)


def _build_optimization_summary(model: OptimizationRunModel) -> OptimizationSummaryResponse:
    """Build API response from persisted optimization state."""
    request_payload = _parse_json(model.parameters_json)
    result_payload = _parse_json(model.result_json)
    best_params = _parse_json(model.best_params_json)
    completed_trials = int(result_payload.get("completed_trials", 0))

    return OptimizationSummaryResponse(
        study_id=model.study_id,
        job_id=model.job_id,
        status=model.status,
        symbol=model.symbol,
        strategy=model.strategy,
        objective_metric=model.objective_metric,
        direction=str(result_payload.get("direction") or request_payload.get("direction", "maximize")),
        n_trials=model.n_trials,
        completed_trials=completed_trials,
        best_value=float(model.best_value) if model.best_value is not None else None,
        best_params=best_params,
    )


@router.post("/optimize", response_model=OptimizationCreateResponse, status_code=status.HTTP_202_ACCEPTED)
def create_optimization_run(
    request: OptimizationRequest,
    db: Session = Depends(get_db),
    celery_app: Celery = Depends(get_celery_app),
) -> OptimizationCreateResponse:
    """Create and enqueue an asynchronous optimization run."""
    job_id = str(uuid4())
    study_id = f"study_{uuid4().hex}"

    now = datetime.now(timezone.utc)
    async_job = AsyncJobModel(
        job_id=job_id,
        job_type="optimization",
        params_json=json.dumps(request.model_dump(mode="json")),
        status="queued",
        result_json=None,
        error_message=None,
        retry_count=0,
        created_at=now,
    )

    optimization_run = OptimizationRunModel(
        study_id=study_id,
        job_id=job_id,
        symbol=request.symbol.strip().upper(),
        strategy=request.strategy.strip().lower(),
        objective_metric=request.objective_metric,
        n_trials=request.n_trials,
        parameters_json=json.dumps(request.model_dump(mode="json")),
        status="queued",
        best_params_json=None,
        best_value=None,
        result_json=None,
        created_at=now,
    )

    try:
        db.add(async_job)
        db.add(optimization_run)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist optimization run",
        ) from exc

    try:
        celery_app.send_task(
            OPTIMIZE_TASK_NAME,
            kwargs={
                "payload": {
                    "study_id": study_id,
                    "request": request.model_dump(mode="json"),
                }
            },
            task_id=job_id,
        )
    except Exception as exc:
        optimization_run.status = "failure"
        optimization_run.result_json = json.dumps({"error": f"Failed to enqueue optimization: {exc}"})
        optimization_run.completed_at = datetime.now(timezone.utc)
        async_job.status = "failure"
        async_job.error_message = f"Failed to enqueue optimization: {exc}"
        async_job.completed_at = datetime.now(timezone.utc)
        db.add(async_job)
        db.add(optimization_run)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Optimization job could not be enqueued. "
                "Ensure Redis broker and Celery worker are running. "
                f"Original error: {exc}"
            ),
        ) from exc

    return OptimizationCreateResponse(study_id=study_id, job_id=job_id, status="queued")


@router.get("/optimize/{study_id}", response_model=OptimizationSummaryResponse)
def get_optimization_summary(
    study_id: str,
    db: Session = Depends(get_db),
) -> OptimizationSummaryResponse:
    """Return persisted optimization summary and best parameters."""
    model = db.scalar(select(OptimizationRunModel).where(OptimizationRunModel.study_id == study_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Study {study_id} not found")

    return _build_optimization_summary(model)


@router.get("/optimize/{study_id}/trials", response_model=TrialListResponse)
def get_optimization_trials(
    study_id: str,
    db: Session = Depends(get_db),
) -> TrialListResponse:
    """List optimization trials from Optuna storage for a study."""
    model = db.scalar(select(OptimizationRunModel).where(OptimizationRunModel.study_id == study_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Study {study_id} not found")

    try:
        trials = list_trials(study_id)
    except optuna.exceptions.StudyNotFound:
        if model.status in {"queued", "running"}:
            trials = []
        else:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Study {study_id} metadata exists but no Optuna study was found",
            ) from None

    return TrialListResponse(
        study_id=study_id,
        status=model.status,
        trials=trials,
    )


@router.get("/optimize/{study_id}/trials/visualization", response_model=TrialVisualizationResponse)
def get_optimization_trial_visualization(
    study_id: str,
    db: Session = Depends(get_db),
) -> TrialVisualizationResponse:
    """Return visualization-friendly points for optimization progress plotting."""
    model = db.scalar(select(OptimizationRunModel).where(OptimizationRunModel.study_id == study_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Study {study_id} not found")

    try:
        trials = list_trials(study_id)
    except optuna.exceptions.StudyNotFound:
        trials = []

    result_payload = _parse_json(model.result_json)
    direction = str(result_payload.get("direction", "maximize"))
    points = build_trial_visualization(trials=trials, direction=direction)

    return TrialVisualizationResponse(
        study_id=study_id,
        objective_metric=model.objective_metric,
        points=points,
    )
