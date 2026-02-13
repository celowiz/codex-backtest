"""Integration tests for asynchronous job API endpoints."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_celery_app
from app.infrastructure.db.base import Base
import app.infrastructure.db.models  # noqa: F401
from app.infrastructure.db.models import AsyncJobModel
from app.infrastructure.db.session import get_db
from app.main import create_app


class _FakeAsyncResult:
    """Minimal AsyncResult stand-in used by the tests."""

    def __init__(self, state: str) -> None:
        self.state = state


class FakeCelery:
    """Minimal Celery app implementation for endpoint testing."""

    def __init__(self) -> None:
        self.state_by_job_id: dict[str, str] = {}

    def send_task(self, name: str, kwargs: dict, task_id: str) -> None:
        assert name == "jobs.backtest_job"
        assert "payload" in kwargs
        self.state_by_job_id[task_id] = "PENDING"

    def AsyncResult(self, job_id: str) -> _FakeAsyncResult:  # noqa: N802
        return _FakeAsyncResult(self.state_by_job_id.get(job_id, "PENDING"))


def _build_test_session_factory(tmp_path: Path) -> sessionmaker[Session]:
    db_path = tmp_path / "jobs_api_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    Base.metadata.create_all(bind=test_engine)
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)


def test_jobs_backtest_submission_status_and_result(tmp_path: Path) -> None:
    """POST/GET jobs endpoints should persist and resolve async job state and result."""
    test_session_local = _build_test_session_factory(tmp_path)

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    fake_celery = FakeCelery()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_celery_app] = lambda: fake_celery

    with TestClient(app) as client:
        submit_response = client.post(
            "/jobs/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
            },
        )
        assert submit_response.status_code == 202
        job_id = submit_response.json()["job_id"]

        fake_celery.state_by_job_id[job_id] = "STARTED"
        status_response = client.get(f"/jobs/{job_id}")
        assert status_response.status_code == 200
        assert status_response.json()["status"] == "running"

        with test_session_local() as session:
            model = session.scalar(select(AsyncJobModel).where(AsyncJobModel.job_id == job_id))
            assert model is not None
            model.status = "success"
            model.result_json = json.dumps({"backtest_id": 42, "metrics": {"sharpe_ratio": 1.7}})
            session.commit()

        fake_celery.state_by_job_id[job_id] = "SUCCESS"
        result_response = client.get(f"/jobs/{job_id}/result")
        assert result_response.status_code == 200
        assert result_response.json()["status"] == "success"
        assert result_response.json()["result"]["backtest_id"] == 42

    app.dependency_overrides.clear()
