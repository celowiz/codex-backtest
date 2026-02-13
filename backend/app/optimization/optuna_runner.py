"""Optuna orchestration utilities for strategy hyperparameter optimization."""

from __future__ import annotations

import json
import math
from typing import Any

import optuna
import pandas as pd

from app.backtesting.engine import VectorizedBacktestEngine
from app.backtesting.workflows import (
    PriceDataNotFoundError,
    prices_to_series,
    sanitize_metrics,
    series_to_records,
    trades_to_records,
)
from app.core.config import get_settings
from app.infrastructure.db.models import BacktestRunModel
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.repositories import SQLMarketDataRepository
from app.optimization.study_models import (
    CategoricalParameterSpec,
    FloatParameterSpec,
    IntParameterSpec,
    OptimizationRequest,
    TrialSummary,
    TrialVisualizationPoint,
)
from app.strategies.registry import StrategyRegistry


def _suggest_parameter(
    trial: optuna.trial.Trial,
    parameter_name: str,
    spec: IntParameterSpec | FloatParameterSpec | CategoricalParameterSpec,
) -> Any:
    """Generate one candidate value based on parameter spec and trial context."""
    if isinstance(spec, IntParameterSpec):
        return trial.suggest_int(parameter_name, low=spec.low, high=spec.high, step=spec.step, log=spec.log)
    if isinstance(spec, FloatParameterSpec):
        suggest_kwargs: dict[str, Any] = {
            "low": spec.low,
            "high": spec.high,
            "log": spec.log,
        }
        if spec.step is not None and not spec.log:
            suggest_kwargs["step"] = spec.step
        return trial.suggest_float(parameter_name, **suggest_kwargs)
    return trial.suggest_categorical(parameter_name, choices=spec.choices)


def _load_market_data(
    repository: SQLMarketDataRepository,
    symbol: str,
    benchmark_symbol: str | None,
) -> tuple[pd.Series, pd.Series | None]:
    """Load strategy prices and optional benchmark returns once per optimization run."""
    prices = repository.get_prices(symbol)
    price_series = prices_to_series(prices)
    if price_series.empty:
        raise PriceDataNotFoundError(f"No prices found for symbol {symbol}")

    benchmark_returns: pd.Series | None = None
    if benchmark_symbol:
        benchmark_prices = repository.get_prices(benchmark_symbol)
        benchmark_series = prices_to_series(benchmark_prices)
        if benchmark_series.empty:
            raise PriceDataNotFoundError(f"No prices found for benchmark symbol {benchmark_symbol}")
        benchmark_returns = benchmark_series.pct_change().fillna(0.0)

    return price_series, benchmark_returns


def _serialize_trial(trial: optuna.trial.FrozenTrial) -> TrialSummary:
    """Normalize an Optuna trial for API responses and JSON persistence."""
    duration_seconds = trial.duration.total_seconds() if trial.duration is not None else None
    value = float(trial.value) if trial.value is not None and math.isfinite(float(trial.value)) else None
    raw_backtest_id = trial.user_attrs.get("backtest_id")
    backtest_id: int | None = None
    if isinstance(raw_backtest_id, int):
        backtest_id = raw_backtest_id
    elif isinstance(raw_backtest_id, str) and raw_backtest_id.isdigit():
        backtest_id = int(raw_backtest_id)

    return TrialSummary(
        number=trial.number,
        state=trial.state.name.lower(),
        value=value,
        params=dict(trial.params),
        duration_seconds=duration_seconds,
        backtest_id=backtest_id,
    )


def _persist_trial_backtest(
    *,
    study_id: str,
    trial_number: int,
    symbol: str,
    strategy: str,
    strategy_parameters: dict[str, Any],
    request: OptimizationRequest,
    result_metrics: dict[str, float],
    returns: pd.Series,
    equity_curve: pd.Series,
    positions: pd.Series,
    trades: pd.DataFrame,
) -> int:
    """Persist one optimization trial as a backtest run visible in history endpoints."""
    run_model = BacktestRunModel(
        symbol=symbol,
        strategy=strategy,
        parameters_json=json.dumps(
            {
                "strategy_parameters": strategy_parameters,
                "execution": {
                    "long_only": request.long_only,
                    "commission": request.commission,
                    "slippage": request.slippage,
                    "initial_capital": request.initial_capital,
                    "benchmark_symbol": request.benchmark_symbol,
                    "benchmark_symbols": [request.benchmark_symbol] if request.benchmark_symbol else [],
                    "start_date": None,
                    "end_date": None,
                },
                "optimization": {
                    "study_id": study_id,
                    "trial_number": trial_number,
                    "objective_metric": request.objective_metric,
                    "direction": request.direction,
                },
            }
        ),
        metrics_json=json.dumps(result_metrics),
        returns_json=json.dumps(series_to_records(returns)),
        equity_curve_json=json.dumps(series_to_records(equity_curve)),
        positions_json=json.dumps(series_to_records(positions)),
        trades_json=json.dumps(trades_to_records(trades)),
        report_path=None,
    )

    with SessionLocal() as session:
        session.add(run_model)
        session.commit()
        session.refresh(run_model)
        return int(run_model.id)


def run_optimization_study(study_id: str, request: OptimizationRequest) -> dict[str, Any]:
    """Run an Optuna study, execute trial backtests, and return summary payload."""
    settings = get_settings()
    storage_url = settings.resolved_optuna_storage_url

    with SessionLocal() as session:
        repository = SQLMarketDataRepository(session)
        symbol = request.symbol.strip().upper()
        benchmark_symbol = request.benchmark_symbol.strip().upper() if request.benchmark_symbol else None
        price_series, benchmark_returns = _load_market_data(repository, symbol=symbol, benchmark_symbol=benchmark_symbol)

    engine = VectorizedBacktestEngine()
    sampler = optuna.samplers.TPESampler(seed=settings.optuna_sampler_seed)
    study = optuna.create_study(
        study_name=study_id,
        storage=storage_url,
        direction=request.direction,
        load_if_exists=True,
        sampler=sampler,
    )
    study.set_user_attr("symbol", symbol)
    study.set_user_attr("strategy", request.strategy.strip().lower())
    study.set_user_attr("objective_metric", request.objective_metric)

    def objective(trial: optuna.trial.Trial) -> float:
        trial_params = {
            name: _suggest_parameter(trial, name, spec)
            for name, spec in request.parameter_space.items()
        }
        strategy_parameters = dict(request.fixed_parameters)
        strategy_parameters.update(trial_params)
        if request.long_only is not None:
            strategy_parameters.setdefault("long_only", request.long_only)

        strategy = StrategyRegistry.create(request.strategy, strategy_parameters)
        result = engine.run(
            prices=price_series,
            strategy=strategy,
            initial_capital=request.initial_capital,
            commission=request.commission,
            slippage=request.slippage,
            benchmark_returns=benchmark_returns,
        )
        metrics = sanitize_metrics(result.metrics)
        backtest_id = _persist_trial_backtest(
            study_id=study_id,
            trial_number=trial.number,
            symbol=symbol,
            strategy=request.strategy.strip().lower(),
            strategy_parameters=strategy_parameters,
            request=request,
            result_metrics=metrics,
            returns=result.returns,
            equity_curve=result.equity_curve,
            positions=result.positions,
            trades=result.trades,
        )
        objective_value = metrics.get(request.objective_metric)
        if objective_value is None:
            available = ", ".join(sorted(metrics.keys()))
            raise ValueError(
                f"Metric '{request.objective_metric}' not produced by backtest. Available metrics: {available}"
            )

        trial.set_user_attr("metrics", metrics)
        trial.set_user_attr("strategy_parameters", strategy_parameters)
        trial.set_user_attr("backtest_id", backtest_id)
        return float(objective_value)

    # TODO: Enable parallel optimization by running multiple workers against shared RDB storage.
    # TODO: Add optuna-dashboard service integration for interactive trial diagnostics.
    # TODO: Extend objective to support multi-objective studies and Pareto frontier APIs.
    study.optimize(objective, n_trials=request.n_trials)

    completed_trials = [trial for trial in study.get_trials(deepcopy=False) if trial.state == optuna.trial.TrialState.COMPLETE]
    if not completed_trials:
        raise ValueError("Optimization did not produce completed trials")

    serialized_trials = [_serialize_trial(trial).model_dump(mode="json") for trial in study.get_trials(deepcopy=False)]
    summary: dict[str, Any] = {
        "study_id": study_id,
        "symbol": symbol,
        "strategy": request.strategy.strip().lower(),
        "objective_metric": request.objective_metric,
        "direction": study.direction.name.lower(),
        "n_trials": request.n_trials,
        "completed_trials": len(completed_trials),
        "best_value": float(study.best_value),
        "best_params": dict(study.best_params),
        "trials": serialized_trials,
        "todos": {
            "parallel_optimization": "TODO: distribute trials across multiple workers using shared Optuna storage",
            "optuna_dashboard": "TODO: add optuna-dashboard process and authenticated route",
            "multi_objective": "TODO: support multi-objective studies with Pareto front endpoints",
        },
    }
    return summary


def load_study(study_id: str) -> optuna.study.Study:
    """Load an existing Optuna study from configured storage."""
    settings = get_settings()
    return optuna.load_study(study_name=study_id, storage=settings.resolved_optuna_storage_url)


def list_trials(study_id: str) -> list[TrialSummary]:
    """Return serialized trial summaries for a given study ID."""
    study = load_study(study_id)
    return [_serialize_trial(trial) for trial in study.get_trials(deepcopy=False)]


def build_trial_visualization(
    trials: list[TrialSummary],
    direction: str,
) -> list[TrialVisualizationPoint]:
    """Build plotting points containing each trial value and best-so-far trajectory."""
    best_so_far: float | None = None
    points: list[TrialVisualizationPoint] = []

    for trial in sorted(trials, key=lambda item: item.number):
        if trial.value is not None and trial.state == "complete":
            if best_so_far is None:
                best_so_far = trial.value
            elif direction == "minimize":
                best_so_far = min(best_so_far, trial.value)
            else:
                best_so_far = max(best_so_far, trial.value)

        points.append(
            TrialVisualizationPoint(
                trial_number=trial.number,
                value=trial.value,
                best_so_far=best_so_far,
            )
        )

    return points
