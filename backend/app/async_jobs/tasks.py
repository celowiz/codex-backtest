"""Asynchronous Celery task handlers for backtests and optimization runs."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from app.async_jobs.celery_app import celery_app
from app.backtesting.schemas import BacktestExecutionRequest
from app.backtesting.workflows import (
    PriceDataNotFoundError,
    build_backtest_run_model,
    execute_backtest,
    upsert_backtest_run_model,
)
from app.infrastructure.db.models import AsyncJobModel, OptimizationRunModel
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.repositories import SQLMarketDataRepository
from app.optimization.optuna_runner import run_optimization_study
from app.optimization.study_models import OptimizationRequest

BACKTEST_TASK_NAME = "jobs.backtest_job"
OPTIMIZE_TASK_NAME = "jobs.optimize_job"
MAX_JOB_RETRIES = 3

logger = logging.getLogger(__name__)
_UNSET = object()


def _utc_now() -> datetime:
    """Return current UTC timestamp with timezone awareness."""
    return datetime.now(timezone.utc)


def _dump_json(payload: dict[str, Any]) -> str:
    """Serialize dictionaries to JSON for persistence."""
    return json.dumps(payload)


def _update_async_job(
    job_id: str,
    *,
    status: str | None = None,
    result: dict[str, Any] | None | object = _UNSET,
    error_message: str | None | object = _UNSET,
    retry_count: int | None = None,
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
) -> None:
    """Update async job lifecycle metadata in a dedicated short-lived session."""
    with SessionLocal() as session:
        model = session.scalar(select(AsyncJobModel).where(AsyncJobModel.job_id == job_id))
        if model is None:
            logger.warning("async_job_not_found_for_update job_id=%s", job_id)
            return

        if status is not None:
            model.status = status
        if result is not _UNSET:
            model.result_json = _dump_json(result) if isinstance(result, dict) else None
        if error_message is not _UNSET:
            model.error_message = error_message
        if retry_count is not None:
            model.retry_count = retry_count
        if started_at is not None:
            model.started_at = started_at
        if completed_at is not None:
            model.completed_at = completed_at

        session.commit()


def _update_optimization_run(
    study_id: str,
    *,
    status: str | None = None,
    best_params: dict[str, Any] | None = None,
    best_value: float | None = None,
    result: dict[str, Any] | None = None,
    completed_at: datetime | None = None,
) -> None:
    """Update persisted optimization run metadata by study ID."""
    with SessionLocal() as session:
        model = session.scalar(select(OptimizationRunModel).where(OptimizationRunModel.study_id == study_id))
        if model is None:
            logger.warning("optimization_run_not_found_for_update study_id=%s", study_id)
            return

        if status is not None:
            model.status = status
        if best_params is not None:
            model.best_params_json = _dump_json(best_params)
        if best_value is not None:
            model.best_value = best_value
        if result is not None:
            model.result_json = _dump_json(result)
        if completed_at is not None:
            model.completed_at = completed_at

        session.commit()


@celery_app.task(bind=True, name=BACKTEST_TASK_NAME)
def backtest_job(self, payload: dict[str, Any]) -> dict[str, Any]:
    """Execute a persisted backtest job and store both run and job outputs."""
    job_id = str(self.request.id)
    _update_async_job(job_id, status="running", started_at=_utc_now(), error_message=None)
    logger.info("backtest_job_started job_id=%s", job_id)

    try:
        request = BacktestExecutionRequest.model_validate(payload)

        with SessionLocal() as session:
            repository = SQLMarketDataRepository(session)
            benchmark_symbols: list[str] = []
            if request.benchmark_symbol:
                benchmark_symbols.append(request.benchmark_symbol)
            if request.benchmark_symbols:
                benchmark_symbols.extend(request.benchmark_symbols)
            output = execute_backtest(request, repository, benchmark_symbols=benchmark_symbols)
            run_model = build_backtest_run_model(output.artifacts)
            run_model = upsert_backtest_run_model(session, run_model)
            session.commit()
            session.refresh(run_model)

        result_payload = {
            "backtest_id": run_model.id,
            "symbol": output.artifacts.symbol,
            "strategy": output.artifacts.strategy,
            "metrics": output.artifacts.metrics,
            "equity_curve": output.artifacts.equity_records,
            "returns": output.artifacts.returns_records,
            "trades": output.artifacts.trades_records,
        }
        _update_async_job(
            job_id,
            status="success",
            result=result_payload,
            completed_at=_utc_now(),
            error_message=None,
        )
        logger.info("backtest_job_completed job_id=%s backtest_id=%s", job_id, run_model.id)
        return result_payload
    except (PriceDataNotFoundError, ValueError) as exc:
        _update_async_job(job_id, status="failure", error_message=str(exc), completed_at=_utc_now())
        logger.exception("backtest_job_failed_non_retryable job_id=%s", job_id)
        raise
    except Exception as exc:  # pragma: no cover - retry timing branch
        if self.request.retries < MAX_JOB_RETRIES:
            retry_count = int(self.request.retries) + 1
            _update_async_job(
                job_id,
                status="queued",
                retry_count=retry_count,
                error_message=f"Retry {retry_count}/{MAX_JOB_RETRIES}: {exc}",
            )
            countdown_seconds = min(2**retry_count, 30)
            logger.warning(
                "backtest_job_retrying job_id=%s retry_count=%s countdown_seconds=%s",
                job_id,
                retry_count,
                countdown_seconds,
            )
            raise self.retry(exc=exc, countdown=countdown_seconds)

        _update_async_job(job_id, status="failure", error_message=str(exc), completed_at=_utc_now())
        logger.exception("backtest_job_failed_terminal job_id=%s", job_id)
        raise


@celery_app.task(bind=True, name=OPTIMIZE_TASK_NAME)
def optimize_job(self, payload: dict[str, Any]) -> dict[str, Any]:
    """Execute Optuna optimization and persist best parameters and trial summaries."""
    job_id = str(self.request.id)
    study_id = str(payload["study_id"])

    _update_async_job(job_id, status="running", started_at=_utc_now(), error_message=None)
    _update_optimization_run(study_id, status="running")
    logger.info("optimize_job_started job_id=%s study_id=%s", job_id, study_id)

    try:
        request = OptimizationRequest.model_validate(payload["request"])
        optimization_summary = run_optimization_study(study_id=study_id, request=request)

        _update_optimization_run(
            study_id,
            status="success",
            best_params=optimization_summary["best_params"],
            best_value=float(optimization_summary["best_value"]),
            result=optimization_summary,
            completed_at=_utc_now(),
        )
        _update_async_job(
            job_id,
            status="success",
            result=optimization_summary,
            completed_at=_utc_now(),
            error_message=None,
        )
        logger.info("optimize_job_completed job_id=%s study_id=%s", job_id, study_id)
        return optimization_summary
    except (PriceDataNotFoundError, ValueError, KeyError) as exc:
        _update_async_job(job_id, status="failure", error_message=str(exc), completed_at=_utc_now())
        _update_optimization_run(study_id, status="failure", result={"error": str(exc)}, completed_at=_utc_now())
        logger.exception("optimize_job_failed_non_retryable job_id=%s study_id=%s", job_id, study_id)
        raise
    except Exception as exc:  # pragma: no cover - retry timing branch
        if self.request.retries < MAX_JOB_RETRIES:
            retry_count = int(self.request.retries) + 1
            _update_async_job(
                job_id,
                status="queued",
                retry_count=retry_count,
                error_message=f"Retry {retry_count}/{MAX_JOB_RETRIES}: {exc}",
            )
            _update_optimization_run(study_id, status="queued")
            countdown_seconds = min(2**retry_count, 30)
            logger.warning(
                "optimize_job_retrying job_id=%s study_id=%s retry_count=%s countdown_seconds=%s",
                job_id,
                study_id,
                retry_count,
                countdown_seconds,
            )
            raise self.retry(exc=exc, countdown=countdown_seconds)

        _update_async_job(job_id, status="failure", error_message=str(exc), completed_at=_utc_now())
        _update_optimization_run(study_id, status="failure", result={"error": str(exc)}, completed_at=_utc_now())
        logger.exception("optimize_job_failed_terminal job_id=%s study_id=%s", job_id, study_id)
        raise
