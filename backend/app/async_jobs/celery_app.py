"""Celery application factory and runtime configuration."""

from __future__ import annotations

from celery import Celery

from app.core.config import get_settings


def create_celery_app() -> Celery:
    """Create and configure the Celery app used by API producers and workers."""
    settings = get_settings()

    app = Celery(
        "quant_research_agent",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.async_jobs.tasks"],
    )

    app.conf.update(
        accept_content=["json"],
        task_serializer="json",
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_default_queue=settings.celery_task_default_queue,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
        task_always_eager=settings.celery_task_always_eager,
        task_eager_propagates=settings.celery_task_eager_propagates,
    )
    return app


celery_app: Celery = create_celery_app()
