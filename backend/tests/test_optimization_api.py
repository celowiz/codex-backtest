"""Integration tests for optimization API endpoints."""

from __future__ import annotations

import json
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_celery_app
from app.infrastructure.db.base import Base
import app.infrastructure.db.models  # noqa: F401
from app.infrastructure.db.models import OptimizationRunModel
from app.infrastructure.db.session import get_db
from app.main import create_app
from app.optimization.study_models import TrialSummary


class FakeCelery:
    """Simple Celery stand-in for optimization route tests."""

    def __init__(self) -> None:
        self.sent_tasks: list[tuple[str, dict, str]] = []

    def send_task(self, name: str, kwargs: dict, task_id: str) -> None:
        self.sent_tasks.append((name, kwargs, task_id))

    def AsyncResult(self, job_id: str):  # noqa: N802
        class _Result:
            state = "PENDING"

        return _Result()


def _build_test_session_factory(tmp_path: Path) -> sessionmaker[Session]:
    db_path = tmp_path / "optimization_api_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    Base.metadata.create_all(bind=test_engine)
    return sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)


def test_create_optimization_run_and_get_summary(tmp_path: Path) -> None:
    """POST /optimize should persist study/job metadata and return queued status."""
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
        response = client.post(
            "/optimize",
            json={
                "symbol": "PETR4.SA",
                "strategy": "rsi",
                "parameter_space": {
                    "period": {"type": "int", "low": 5, "high": 30, "step": 1},
                    "oversold": {"type": "float", "low": 20.0, "high": 40.0, "step": 1.0},
                    "overbought": {"type": "float", "low": 60.0, "high": 80.0, "step": 1.0},
                },
                "fixed_parameters": {"long_only": True},
                "objective_metric": "sharpe_ratio",
                "direction": "maximize",
                "n_trials": 5,
            },
        )

        assert response.status_code == 202
        payload = response.json()
        assert payload["status"] == "queued"

        summary_response = client.get(f"/optimize/{payload['study_id']}")
        assert summary_response.status_code == 200
        assert summary_response.json()["status"] == "queued"
        assert summary_response.json()["objective_metric"] == "sharpe_ratio"

    with test_session_local() as session:
        model = session.scalar(select(OptimizationRunModel).where(OptimizationRunModel.study_id == payload["study_id"]))
        assert model is not None
        assert model.status == "queued"

    app.dependency_overrides.clear()


def test_list_and_visualize_trials(tmp_path: Path, monkeypatch) -> None:
    """Trials endpoints should return serialized trials and plotting points."""
    test_session_local = _build_test_session_factory(tmp_path)

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    with test_session_local() as session:
        session.add(
            OptimizationRunModel(
                study_id="study_test_1",
                job_id="job-1",
                symbol="PETR4.SA",
                strategy="rsi",
                objective_metric="sharpe_ratio",
                n_trials=3,
                parameters_json=json.dumps({"direction": "maximize", "n_trials": 3}),
                status="success",
                best_params_json=json.dumps({"period": 14}),
                best_value=1.2,
                result_json=json.dumps({"direction": "maximize", "completed_trials": 3}),
                created_at=datetime.now(timezone.utc),
            )
        )
        session.commit()

    def fake_list_trials(_: str) -> list[TrialSummary]:
        return [
            TrialSummary(number=0, state="complete", value=0.8, params={"period": 10}, duration_seconds=0.3),
            TrialSummary(number=1, state="complete", value=1.2, params={"period": 14}, duration_seconds=0.2),
            TrialSummary(number=2, state="pruned", value=None, params={"period": 20}, duration_seconds=0.1),
        ]

    import app.optimization.api_routes as optimization_routes

    monkeypatch.setattr(optimization_routes, "list_trials", fake_list_trials)

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        trials_response = client.get("/optimize/study_test_1/trials")
        assert trials_response.status_code == 200
        trials_payload = trials_response.json()
        assert len(trials_payload["trials"]) == 3

        visualization_response = client.get("/optimize/study_test_1/trials/visualization")
        assert visualization_response.status_code == 200
        points = visualization_response.json()["points"]
        assert len(points) == 3
        assert points[1]["best_so_far"] == 1.2

    app.dependency_overrides.clear()
