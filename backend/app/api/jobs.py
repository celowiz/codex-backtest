"""Asynchronous job submission and status endpoints."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from celery import Celery
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.dependencies import get_celery_app, require_jobs_api_key
from app.async_jobs.tasks import BACKTEST_TASK_NAME
from app.backtesting.schemas import BacktestExecutionRequest
from app.infrastructure.db.models import AsyncJobModel
from app.infrastructure.db.session import get_db

router = APIRouter(tags=["jobs"], dependencies=[Depends(require_jobs_api_key)])
logger = logging.getLogger(__name__)

TERMINAL_STATUSES = {"success", "failure"}
TASK_STATE_TO_STATUS = {
    "PENDING": "queued",
    "RECEIVED": "queued",
    "STARTED": "running",
    "RETRY": "queued",
    "SUCCESS": "success",
    "FAILURE": "failure",
    "REVOKED": "failure",
}


class JobSubmissionResponse(BaseModel):
    """Response payload returned after enqueuing an async job."""

    job_id: str
    status: str


class JobStatusResponse(BaseModel):
    """Current state and metadata for a background job."""

    job_id: str
    job_type: str
    status: str
    retry_count: int
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    error_message: str | None


class JobResultResponse(BaseModel):
    """Resolved result payload for a background job."""

    job_id: str
    status: str
    result: dict[str, Any] | None
    error_message: str | None


def _resolve_job_status(model: AsyncJobModel, celery_app: Celery) -> str:
    """Resolve final status combining persisted metadata and Celery task state."""
    if model.status in TERMINAL_STATUSES:
        return model.status

    try:
        state = celery_app.AsyncResult(model.job_id).state
    except Exception as exc:  # pragma: no cover - broker not available in isolated tests
        logger.warning("celery_state_resolution_failed job_id=%s error=%s", model.job_id, exc)
        return model.status

    return TASK_STATE_TO_STATUS.get(state, model.status)


@router.post("/jobs/backtest", response_model=JobSubmissionResponse, status_code=status.HTTP_202_ACCEPTED)
def submit_backtest_job(
    request: BacktestExecutionRequest,
    db: Session = Depends(get_db),
    celery_app: Celery = Depends(get_celery_app),
) -> JobSubmissionResponse:
    """Submit a backtest execution job and return immediately with job ID."""
    job_id = str(uuid4())
    job_model = AsyncJobModel(
        job_id=job_id,
        job_type="backtest",
        params_json=json.dumps(request.model_dump(mode="json")),
        status="queued",
        result_json=None,
        error_message=None,
        retry_count=0,
    )

    try:
        db.add(job_model)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to persist job") from exc

    try:
        celery_app.send_task(BACKTEST_TASK_NAME, kwargs={"payload": request.model_dump(mode="json")}, task_id=job_id)
    except Exception as exc:
        now = datetime.now(timezone.utc)
        job_model.status = "failure"
        job_model.error_message = f"Failed to enqueue job: {exc}"
        job_model.completed_at = now
        db.add(job_model)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=(
                "Backtest job could not be enqueued. "
                "Ensure Redis broker and Celery worker are running. "
                f"Original error: {exc}"
            ),
        ) from exc

    return JobSubmissionResponse(job_id=job_id, status="queued")


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    celery_app: Celery = Depends(get_celery_app),
) -> JobStatusResponse:
    """Return async job status by ID."""
    model = db.scalar(select(AsyncJobModel).where(AsyncJobModel.job_id == job_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found")

    resolved_status = _resolve_job_status(model, celery_app)
    if resolved_status != model.status and model.status not in TERMINAL_STATUSES:
        model.status = resolved_status
        if resolved_status == "running" and model.started_at is None:
            model.started_at = datetime.now(timezone.utc)
        if resolved_status in TERMINAL_STATUSES and model.completed_at is None:
            model.completed_at = datetime.now(timezone.utc)
        db.commit()

    return JobStatusResponse(
        job_id=model.job_id,
        job_type=model.job_type,
        status=model.status,
        retry_count=model.retry_count,
        created_at=model.created_at,
        started_at=model.started_at,
        completed_at=model.completed_at,
        error_message=model.error_message,
    )


@router.get("/jobs/{job_id}/result", response_model=JobResultResponse)
def get_job_result(
    job_id: str,
    db: Session = Depends(get_db),
    celery_app: Celery = Depends(get_celery_app),
) -> JobResultResponse:
    """Return async job result if available, otherwise current status."""
    model = db.scalar(select(AsyncJobModel).where(AsyncJobModel.job_id == job_id))
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Job {job_id} not found")

    resolved_status = _resolve_job_status(model, celery_app)
    if resolved_status != model.status and model.status not in TERMINAL_STATUSES:
        model.status = resolved_status
        db.commit()

    if model.result_json:
        result_payload = json.loads(model.result_json)
    else:
        result_payload = None

    return JobResultResponse(
        job_id=model.job_id,
        status=model.status,
        result=result_payload,
        error_message=model.error_message,
    )
