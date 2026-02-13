"""Celery worker entrypoint module."""

from __future__ import annotations

from app.async_jobs.celery_app import celery_app

app = celery_app
