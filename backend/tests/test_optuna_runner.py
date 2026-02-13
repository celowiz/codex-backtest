"""Tests for Optuna runner persistence side effects."""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.base import Base
from app.infrastructure.db.models import AssetModel, BacktestRunModel, PriceModel
import app.optimization.optuna_runner as optuna_runner
from app.optimization.study_models import OptimizationRequest


def _build_test_session_factory(tmp_path: Path) -> tuple[sessionmaker[Session], Path]:
    db_path = tmp_path / "optuna_runner_test.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    Base.metadata.create_all(bind=engine)
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session), db_path


def _seed_prices(session_local: sessionmaker[Session], symbol: str) -> None:
    with session_local() as session:
        asset = AssetModel(symbol=symbol, name=symbol)
        session.add(asset)
        session.flush()

        start = date(2022, 1, 1)
        for offset in range(180):
            current_date = start + timedelta(days=offset)
            close = 100.0 + (offset * 0.2) + ((offset % 7) - 3) * 0.35
            session.add(
                PriceModel(
                    asset_id=asset.id,
                    date=current_date,
                    open=close * 0.995,
                    high=close * 1.01,
                    low=close * 0.99,
                    close=close,
                    adjusted_close=close,
                    volume=1_000_000 + offset,
                )
            )

        session.commit()


def test_run_optimization_study_persists_trials_as_backtests(tmp_path: Path, monkeypatch) -> None:
    """Each completed optimization trial should be stored as a historical backtest run."""
    session_local, _ = _build_test_session_factory(tmp_path)
    _seed_prices(session_local, symbol="AAPL")

    class _FakeSettings:
        def __init__(self, storage_path: Path) -> None:
            self.resolved_optuna_storage_url = f"sqlite:///{storage_path}"
            self.optuna_sampler_seed = 7

    monkeypatch.setattr(optuna_runner, "SessionLocal", session_local)
    monkeypatch.setattr(optuna_runner, "get_settings", lambda: _FakeSettings(tmp_path / "optuna_storage.db"))

    request = OptimizationRequest.model_validate(
        {
            "symbol": "AAPL",
            "strategy": "rsi",
            "parameter_space": {
                "period": {"type": "int", "low": 5, "high": 20, "step": 1},
                "oversold": {"type": "float", "low": 20.0, "high": 35.0, "step": 1.0},
                "overbought": {"type": "float", "low": 65.0, "high": 85.0, "step": 1.0},
            },
            "long_only": True,
            "objective_metric": "sharpe_ratio",
            "direction": "maximize",
            "n_trials": 4,
        }
    )

    summary = optuna_runner.run_optimization_study(study_id="study_runner_persist", request=request)
    assert summary["completed_trials"] == 4

    with session_local() as session:
        runs = session.scalars(select(BacktestRunModel).order_by(BacktestRunModel.id.asc())).all()
        assert len(runs) == 4

        trial_numbers: set[int] = set()
        for run in runs:
            payload = json.loads(run.parameters_json)
            optimization_payload = payload["optimization"]
            execution_payload = payload["execution"]
            trial_numbers.add(int(optimization_payload["trial_number"]))

            assert optimization_payload["study_id"] == "study_runner_persist"
            assert optimization_payload["objective_metric"] == "sharpe_ratio"
            assert execution_payload["initial_capital"] == request.initial_capital
            assert run.symbol == "AAPL"
            assert run.strategy == "rsi"

        assert trial_numbers == {0, 1, 2, 3}

    trials = optuna_runner.list_trials("study_runner_persist")
    assert len(trials) == 4
    assert all(trial.backtest_id is not None for trial in trials)
