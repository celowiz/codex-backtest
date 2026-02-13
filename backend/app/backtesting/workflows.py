"""Reusable backtest workflow helpers for APIs and asynchronous jobs."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.backtesting.engine import VectorizedBacktestEngine
from app.backtesting.execution import normalize_signals
from app.backtesting.models import BacktestResult
from app.backtesting.portfolio import compute_equity_curve
from app.backtesting.schemas import BacktestExecutionRequest
from app.domain.entities import Price
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.models import BacktestRunModel
from app.strategies.registry import StrategyRegistry


class PriceDataNotFoundError(LookupError):
    """Raised when no prices are available for a symbol."""


_B3_TICKER_PATTERN = re.compile(r"^[A-Z]{4}\d{1,2}$")


@dataclass(slots=True)
class BacktestExecutionArtifacts:
    """Serialized and normalized outputs from a backtest execution."""

    symbol: str
    strategy: str
    persisted_parameters: dict[str, Any]
    metrics: dict[str, float]
    candles_records: list[dict[str, float | str]]
    returns_records: list[dict[str, float | str | None]]
    equity_records: list[dict[str, float | str | None]]
    buy_and_hold_records: list[dict[str, float | str | None]]
    benchmark_records: list[dict[str, Any]]
    positions_records: list[dict[str, float | str | None]]
    signals_records: list[dict[str, float | str | None]]
    shares_records: list[dict[str, float | str | None]]
    indicators_records: list[dict[str, Any]]
    trades_records: list[dict[str, float | str | int]]


@dataclass(slots=True)
class BacktestExecutionOutput:
    """Backtest execution output including raw in-memory result."""

    artifacts: BacktestExecutionArtifacts
    result: BacktestResult


def prices_to_series(prices: Sequence[Price]) -> pd.Series:
    """Convert domain price entities to a de-duplicated adjusted-close series."""
    if not prices:
        return pd.Series(dtype=float)

    index = pd.to_datetime([price.date for price in prices])
    values = [float(price.adjusted_close if price.adjusted_close > 0 else price.close) for price in prices]
    series = pd.Series(values, index=index, dtype=float).sort_index()
    return series[~series.index.duplicated(keep="last")]


def prices_to_candles(prices: Sequence[Price]) -> list[dict[str, float | str]]:
    """Serialize Price entities to OHLCV candle records."""
    return [
        {
            "date": price.date.isoformat(),
            "open": float(price.open),
            "high": float(price.high),
            "low": float(price.low),
            "close": float(price.close),
            "volume": float(price.volume),
        }
        for price in prices
    ]


def series_to_records(series: pd.Series, *, non_finite_value: float | None = 0.0) -> list[dict[str, float | str | None]]:
    """Serialize a pandas series into date/value records."""
    records: list[dict[str, float | str | None]] = []
    for index, value in series.items():
        numeric = float(value)
        serialized_value = numeric if math.isfinite(numeric) else non_finite_value
        records.append(
            {
                "date": pd.Timestamp(index).date().isoformat(),
                "value": serialized_value,
            }
        )
    return records


def trades_to_records(trades: pd.DataFrame) -> list[dict[str, float | str | int]]:
    """Serialize trade dataframe rows into JSON-safe records."""
    if trades.empty:
        return []

    records = trades.copy()
    records["entry_date"] = pd.to_datetime(records["entry_date"]).dt.date.astype(str)
    records["exit_date"] = pd.to_datetime(records["exit_date"]).dt.date.astype(str)
    return records.to_dict(orient="records")


def records_to_series(records: list[dict[str, Any]]) -> pd.Series:
    """Rebuild a pandas series from persisted date/value records."""
    if not records:
        return pd.Series(dtype=float)

    index = pd.to_datetime([item["date"] for item in records])
    values = [float(item["value"]) if item.get("value") is not None else float("nan") for item in records]
    return pd.Series(values, index=index, dtype=float)


def records_to_trades(records: list[dict[str, Any]]) -> pd.DataFrame:
    """Rebuild a trade dataframe from persisted records."""
    if not records:
        return pd.DataFrame(
            columns=["entry_date", "exit_date", "position_type", "gross_return", "net_return", "duration"]
        )

    trades = pd.DataFrame.from_records(records)
    trades["entry_date"] = pd.to_datetime(trades["entry_date"])
    trades["exit_date"] = pd.to_datetime(trades["exit_date"])
    return trades


def sanitize_metrics(metrics: dict[str, float]) -> dict[str, float]:
    """Normalize non-finite metric values to zero for JSON payloads."""
    sanitized: dict[str, float] = {}
    for key, value in metrics.items():
        numeric = float(value)
        sanitized[key] = numeric if math.isfinite(numeric) else 0.0
    return sanitized


def compute_trade_constant_shares(positions: pd.Series, equity_curve: pd.Series, prices: pd.Series) -> pd.Series:
    """Compute signed shares that remain constant from entry until position changes."""
    aligned_positions = positions.astype(float).reindex(prices.index).fillna(0.0)
    aligned_equity = equity_curve.astype(float).reindex(prices.index).ffill()
    aligned_prices = prices.astype(float).reindex(prices.index)

    entry_mask = (aligned_positions != 0.0) & (aligned_positions != aligned_positions.shift(1, fill_value=0.0))
    entry_equity = aligned_equity.where(entry_mask).ffill()
    entry_prices = aligned_prices.where(entry_mask).ffill()

    base_shares = entry_equity.div(entry_prices).replace([float("inf"), float("-inf")], 0.0).fillna(0.0)
    base_shares = base_shares.clip(lower=0.0).map(math.floor).astype(float)
    shares = aligned_positions.mul(base_shares).where(aligned_positions != 0.0, 0.0)
    return shares.astype(float)


def serialize_indicators(
    indicator_series_map: dict[str, pd.Series],
    indicator_levels: dict[str, float],
    indicator_placements: dict[str, str],
) -> list[dict[str, Any]]:
    """Serialize indicator series including placement metadata for chart layout."""
    records: list[dict[str, Any]] = []
    for name, series in indicator_series_map.items():
        placement = indicator_placements.get(name, "separate")
        if placement not in {"overlay_price", "separate"}:
            placement = "separate"

        records.append(
            {
                "name": name,
                "series": series_to_records(series, non_finite_value=None),
                "levels": indicator_levels,
                "placement": placement,
            }
        )
    return records


def symbol_candidates(symbol: str) -> list[str]:
    """Return candidate symbol variants to improve local developer ergonomics."""
    normalized = symbol.strip().upper()
    candidates = [normalized]

    if "." not in normalized and _B3_TICKER_PATTERN.fullmatch(normalized):
        candidates.append(f"{normalized}.SA")

    return candidates


def resolve_symbol_with_prices(
    symbol: str,
    repository: MarketDataRepository,
    *,
    label: str = "symbol",
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[str, pd.Series]:
    """Resolve the first symbol variant with available prices, else raise actionable error."""
    candidates = symbol_candidates(symbol)
    for candidate in candidates:
        prices = repository.get_prices(candidate, start_date=start_date, end_date=end_date)
        series = prices_to_series(prices)
        if not series.empty:
            return candidate, series

    original = symbol.strip().upper()
    date_hint = ""
    if start_date is not None or end_date is not None:
        start = start_date.isoformat() if start_date is not None else "..."
        end = end_date.isoformat() if end_date is not None else "..."
        date_hint = f" in range {start} to {end}"
    sync_hint = f"Sync prices first with POST /assets/{original}/sync."
    b3_hint = (
        f" For B3 tickers, try {original}.SA (example: PETR4.SA)."
        if len(candidates) > 1
        else ""
    )
    raise PriceDataNotFoundError(f"No prices found for {label} {original}{date_hint}. {sync_hint}{b3_hint}")


def execute_backtest(
    request: BacktestExecutionRequest,
    repository: MarketDataRepository,
    *,
    benchmark_symbols: Sequence[str] | None = None,
) -> BacktestExecutionOutput:
    """Execute and serialize a backtest request against persisted market data."""
    primary_symbol, price_series = resolve_symbol_with_prices(
        request.symbol,
        repository,
        label="symbol",
        start_date=request.start_date,
        end_date=request.end_date,
    )
    price_rows = repository.get_prices(primary_symbol, start_date=request.start_date, end_date=request.end_date)

    normalized_benchmarks: list[str] = []
    seen_benchmarks: set[str] = set()
    for raw_benchmark in benchmark_symbols or []:
        cleaned = raw_benchmark.strip().upper()
        if not cleaned or cleaned in seen_benchmarks:
            continue
        seen_benchmarks.add(cleaned)
        normalized_benchmarks.append(cleaned)
    primary_benchmark_returns: pd.Series | None = None
    benchmark_records: list[dict[str, Any]] = []
    for benchmark_symbol in normalized_benchmarks:
        resolved_symbol, benchmark_series = resolve_symbol_with_prices(
            benchmark_symbol,
            repository,
            label="benchmark symbol",
            start_date=request.start_date,
            end_date=request.end_date,
        )
        returns = benchmark_series.pct_change().fillna(0.0)
        equity = compute_equity_curve(returns, request.initial_capital)
        benchmark_records.append(
            {
                "symbol": resolved_symbol,
                "equity_curve": series_to_records(equity),
            }
        )
        if primary_benchmark_returns is None:
            primary_benchmark_returns = returns

    strategy_parameters = dict(request.parameters)
    if request.long_only is not None:
        strategy_parameters.setdefault("long_only", request.long_only)

    strategy = StrategyRegistry.create(request.strategy, strategy_parameters)
    indicator_series_map = strategy.indicator_series(price_series)
    indicator_levels = strategy.indicator_levels() if indicator_series_map else {}
    indicator_placements = strategy.indicator_placements() if indicator_series_map else {}
    indicators_records = serialize_indicators(indicator_series_map, indicator_levels, indicator_placements)

    raw_signals = strategy.generate_signals(price_series)
    signals = normalize_signals(raw_signals, price_series.index)

    engine = VectorizedBacktestEngine()
    result = engine.run(
        prices=price_series,
        strategy=strategy,
        initial_capital=request.initial_capital,
        commission=request.commission,
        slippage=request.slippage,
        benchmark_returns=primary_benchmark_returns,
    )

    positions = result.positions.reindex(price_series.index).fillna(0.0)
    shares = compute_trade_constant_shares(positions=positions, equity_curve=result.equity_curve, prices=price_series)
    buy_and_hold_returns = price_series.pct_change().fillna(0.0)
    buy_and_hold_equity = compute_equity_curve(buy_and_hold_returns, request.initial_capital)

    artifacts = BacktestExecutionArtifacts(
        symbol=primary_symbol,
        strategy=request.strategy.strip().lower(),
        persisted_parameters={
            "strategy_parameters": strategy_parameters,
            "execution": {
                "long_only": request.long_only,
                "commission": request.commission,
                "slippage": request.slippage,
                "initial_capital": request.initial_capital,
                "benchmark_symbol": request.benchmark_symbol,
                "benchmark_symbols": normalized_benchmarks,
                "start_date": request.start_date.isoformat() if request.start_date else None,
                "end_date": request.end_date.isoformat() if request.end_date else None,
            },
        },
        metrics=sanitize_metrics(result.metrics),
        candles_records=prices_to_candles(price_rows),
        returns_records=series_to_records(result.returns),
        equity_records=series_to_records(result.equity_curve),
        buy_and_hold_records=series_to_records(buy_and_hold_equity),
        benchmark_records=benchmark_records,
        positions_records=series_to_records(result.positions),
        signals_records=series_to_records(signals),
        shares_records=series_to_records(shares),
        indicators_records=indicators_records,
        trades_records=trades_to_records(result.trades),
    )
    return BacktestExecutionOutput(artifacts=artifacts, result=result)


def build_backtest_run_model(artifacts: BacktestExecutionArtifacts) -> BacktestRunModel:
    """Build a database model from serialized backtest artifacts."""
    return BacktestRunModel(
        symbol=artifacts.symbol,
        strategy=artifacts.strategy,
        parameters_json=canonical_json_dumps(artifacts.persisted_parameters),
        metrics_json=json.dumps(artifacts.metrics),
        returns_json=json.dumps(artifacts.returns_records),
        equity_curve_json=json.dumps(artifacts.equity_records),
        positions_json=json.dumps(artifacts.positions_records),
        trades_json=json.dumps(artifacts.trades_records),
        report_path=None,
    )


def canonical_json_dumps(payload: Any) -> str:
    """Serialize JSON payload with deterministic key ordering."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def canonicalize_parameters_json(parameters_json: str) -> str:
    """Normalize persisted parameters JSON into a canonical representation."""
    try:
        payload = json.loads(parameters_json)
    except json.JSONDecodeError:
        payload = {}

    if not isinstance(payload, dict):
        payload = {}

    return canonical_json_dumps(payload)


def upsert_backtest_run_model(session: Session, run_model: BacktestRunModel) -> BacktestRunModel:
    """Insert or overwrite a run when symbol+strategy+inputs match exactly."""
    normalized_parameters = canonicalize_parameters_json(run_model.parameters_json)
    run_model.parameters_json = normalized_parameters

    candidates = session.scalars(
        select(BacktestRunModel)
        .where(
            BacktestRunModel.symbol == run_model.symbol,
            BacktestRunModel.strategy == run_model.strategy,
        )
        .order_by(BacktestRunModel.id.desc())
    ).all()

    matching_candidates = [
        candidate
        for candidate in candidates
        if canonicalize_parameters_json(candidate.parameters_json) == normalized_parameters
    ]
    if not matching_candidates:
        session.add(run_model)
        return run_model

    existing = matching_candidates[0]
    for duplicate in matching_candidates[1:]:
        session.delete(duplicate)

    existing.parameters_json = normalized_parameters
    existing.metrics_json = run_model.metrics_json
    existing.returns_json = run_model.returns_json
    existing.equity_curve_json = run_model.equity_curve_json
    existing.positions_json = run_model.positions_json
    existing.trades_json = run_model.trades_json
    existing.report_path = None
    return existing


def load_backtest_result(model: BacktestRunModel) -> BacktestResult:
    """Hydrate in-memory backtest result object from persisted database row."""
    returns_records = json.loads(model.returns_json)
    equity_records = json.loads(model.equity_curve_json)
    positions_records = json.loads(model.positions_json)
    trades_records = json.loads(model.trades_json)
    metrics = json.loads(model.metrics_json)

    return BacktestResult(
        returns=records_to_series(returns_records),
        equity_curve=records_to_series(equity_records),
        positions=records_to_series(positions_records),
        trades=records_to_trades(trades_records),
        metrics={key: float(value) for key, value in metrics.items()},
    )
