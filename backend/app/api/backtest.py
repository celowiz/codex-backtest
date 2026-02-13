"""Backtesting API endpoints."""

from __future__ import annotations

import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.backtesting.schemas import BacktestExecutionRequest
from app.backtesting.workflows import (
    PriceDataNotFoundError,
    build_backtest_run_model,
    execute_backtest,
    load_backtest_result,
    symbol_candidates,
    upsert_backtest_run_model,
)
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.models import BacktestRunModel
from app.infrastructure.db.session import get_db
from app.reporting.quantstats_adapter import QuantStatsReporter
from app.services.bcb_sgs_service import BcbSgsService
from app.services.yahoo_market_data_service import YahooMarketDataService

from app.api.dependencies import get_bcb_sgs_service, get_market_data_repository, get_yahoo_market_data_service

router = APIRouter(tags=["backtesting"])
logger = logging.getLogger(__name__)
_START_COVERAGE_TOLERANCE_DAYS = 7


class BacktestRequest(BacktestExecutionRequest):
    """Input payload for executing a backtest."""


class SeriesPoint(BaseModel):
    """Time series point for JSON responses."""

    date: str
    value: float


class IndicatorSeriesPoint(BaseModel):
    """Indicator point preserving warm-up gaps as null."""

    date: str
    value: float | None


class CandlePoint(BaseModel):
    """OHLCV candle data for charting."""

    date: str
    open: float
    high: float
    low: float
    close: float
    volume: float


class IndicatorSeries(BaseModel):
    """Indicator series payload with optional levels."""

    name: str
    series: list[IndicatorSeriesPoint]
    levels: dict[str, float]
    placement: Literal["overlay_price", "separate"] = "separate"


class BenchmarkSeries(BaseModel):
    """Benchmark equity curve series payload."""

    symbol: str
    equity_curve: list[SeriesPoint]


class TradePoint(BaseModel):
    """Trade log point for JSON responses."""

    entry_date: str
    exit_date: str
    position_type: str
    gross_return: float
    net_return: float
    duration: int


class BacktestResponse(BaseModel):
    """Output payload for executed backtest."""

    backtest_id: int
    metrics: dict[str, float]
    candles: list[CandlePoint]
    equity_curve: list[SeriesPoint]
    buy_and_hold: list[SeriesPoint]
    benchmarks: list[BenchmarkSeries]
    returns: list[SeriesPoint]
    positions: list[SeriesPoint]
    signals: list[SeriesPoint]
    shares: list[SeriesPoint]
    indicators: list[IndicatorSeries] = Field(default_factory=list)
    indicator: IndicatorSeries | None = None
    trades: list[TradePoint]


class BacktestExecutionInputs(BaseModel):
    """Backtest execution inputs captured for history and reproducibility."""

    strategy_parameters: dict[str, Any] = Field(default_factory=dict)
    long_only: bool | None = None
    commission: float | None = None
    slippage: float | None = None
    initial_capital: float | None = None
    benchmark_symbol: str | None = None
    benchmark_symbols: list[str] | None = None
    start_date: str | None = None
    end_date: str | None = None


class BacktestHistoryItemResponse(BaseModel):
    """Backtest history list item."""

    backtest_id: int
    symbol: str
    strategy: str
    created_at: str
    metrics: dict[str, float]
    inputs: BacktestExecutionInputs
    report_available: bool


class BacktestHistoryDetailResponse(BaseModel):
    """Detailed persisted backtest payload for history screens."""

    backtest_id: int
    symbol: str
    strategy: str
    created_at: str
    metrics: dict[str, float]
    inputs: BacktestExecutionInputs
    equity_curve: list[SeriesPoint]
    returns: list[SeriesPoint]
    positions: list[SeriesPoint]
    trades: list[TradePoint]
    report_available: bool


def _parse_run_inputs(parameters_json: str) -> BacktestExecutionInputs:
    """Parse persisted parameters while supporting legacy and current payload formats."""
    try:
        payload = json.loads(parameters_json)
    except json.JSONDecodeError:
        payload = {}

    if not isinstance(payload, dict):
        return BacktestExecutionInputs()

    # Legacy payloads stored only strategy parameters at root.
    if "strategy_parameters" not in payload and "execution" not in payload:
        return BacktestExecutionInputs(strategy_parameters=payload)

    strategy_parameters = payload.get("strategy_parameters")
    execution = payload.get("execution")

    if not isinstance(strategy_parameters, dict):
        strategy_parameters = {}
    if not isinstance(execution, dict):
        execution = {}

    return BacktestExecutionInputs(
        strategy_parameters=strategy_parameters,
        long_only=execution.get("long_only"),
        commission=execution.get("commission"),
        slippage=execution.get("slippage"),
        initial_capital=execution.get("initial_capital"),
        benchmark_symbol=execution.get("benchmark_symbol"),
        benchmark_symbols=execution.get("benchmark_symbols"),
        start_date=execution.get("start_date"),
        end_date=execution.get("end_date"),
    )


def _report_available(model: BacktestRunModel) -> bool:
    if not model.report_path:
        return False
    return Path(model.report_path).exists()


def _collect_benchmark_symbols(request: BacktestRequest) -> list[str]:
    raw_symbols: list[str] = []
    if request.benchmark_symbol:
        raw_symbols.append(request.benchmark_symbol)
    if request.benchmark_symbols:
        raw_symbols.extend(request.benchmark_symbols)
    normalized = [symbol.strip().upper() for symbol in raw_symbols if symbol and symbol.strip()]
    seen: set[str] = set()
    unique: list[str] = []
    for symbol in normalized:
        if symbol in seen:
            continue
        seen.add(symbol)
        unique.append(symbol)
    return unique


def _auto_sync_for_request(
    request: BacktestRequest,
    repository: MarketDataRepository,
    yahoo_service: YahooMarketDataService,
    bcb_service: BcbSgsService,
    *,
    only_when_missing_coverage: bool = False,
) -> tuple[list[str], int]:
    """Auto-sync primary and benchmark symbols used in a backtest request."""
    attempted: list[str] = []
    seen: set[str] = set()
    total_rows = 0

    raw_symbols = [request.symbol, *_collect_benchmark_symbols(request)]

    for raw_symbol in raw_symbols:
        normalized_symbol = raw_symbol.strip().upper()
        if normalized_symbol == "CDI":
            if only_when_missing_coverage and not _needs_sync_for_date_range(
                "CDI",
                repository,
                start_date=request.start_date,
                end_date=request.end_date,
            ):
                continue
            attempted.append("CDI")
            total_rows += bcb_service.sync_cdi(start_date=request.start_date, end_date=request.end_date)
            continue
        for candidate in symbol_candidates(raw_symbol):
            if candidate in seen:
                continue
            seen.add(candidate)
            if only_when_missing_coverage and not _needs_sync_for_date_range(
                candidate,
                repository,
                start_date=request.start_date,
                end_date=request.end_date,
            ):
                continue
            attempted.append(candidate)
            total_rows += yahoo_service.sync_symbol(
                candidate,
                start_date=request.start_date,
                end_date=request.end_date,
            )

    return attempted, total_rows


def _needs_sync_for_date_range(
    symbol: str,
    repository: MarketDataRepository,
    *,
    start_date: date | None,
    end_date: date | None,
) -> bool:
    """Return whether local prices do not cover the requested interval."""
    normalized_symbol = symbol.strip().upper()
    latest_date = repository.get_latest_price_date(normalized_symbol)
    earliest_date = repository.get_earliest_price_date(normalized_symbol)

    if latest_date is None or earliest_date is None:
        return True
    if start_date is not None and latest_date < start_date:
        return True
    if end_date is not None and earliest_date > end_date:
        return True
    if (
        start_date is not None
        and earliest_date > (start_date + timedelta(days=_START_COVERAGE_TOLERANCE_DAYS))
    ):
        return True
    if end_date is not None and latest_date < end_date:
        return True

    return False


@router.post("/backtest", response_model=BacktestResponse, status_code=status.HTTP_200_OK)
def run_backtest(
    request: BacktestRequest,
    db: Session = Depends(get_db),
    repository: MarketDataRepository = Depends(get_market_data_repository),
    yahoo_service: YahooMarketDataService = Depends(get_yahoo_market_data_service),
    bcb_service: BcbSgsService = Depends(get_bcb_sgs_service),
) -> BacktestResponse:
    """Run vectorized backtest for a given symbol and strategy."""
    logger.info(
        "backtest_request symbol=%s strategy=%s long_only=%s initial_capital=%s start_date=%s end_date=%s",
        request.symbol,
        request.strategy,
        request.long_only,
        request.initial_capital,
        request.start_date,
        request.end_date,
    )

    try:
        pre_synced_symbols, pre_rows_inserted = _auto_sync_for_request(
            request,
            repository,
            yahoo_service,
            bcb_service,
            only_when_missing_coverage=True,
        )
        if pre_synced_symbols:
            db.commit()
            logger.info(
                "backtest_autosync_coverage_done symbol=%s attempted=%s rows_inserted=%s",
                request.symbol,
                pre_synced_symbols,
                pre_rows_inserted,
            )
    except (SQLAlchemyError, ValueError, RuntimeError) as pre_sync_exc:
        db.rollback()
        logger.exception("backtest_autosync_coverage_failed symbol=%s", request.symbol)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to auto-sync prices for symbol {request.symbol.strip().upper()}: {pre_sync_exc}",
        ) from pre_sync_exc

    try:
        output = execute_backtest(
            request,
            repository,
            benchmark_symbols=_collect_benchmark_symbols(request),
        )
    except PriceDataNotFoundError as exc:
        logger.info("backtest_autosync_start symbol=%s detail=%s", request.symbol, str(exc))
        try:
            synced_symbols, rows_inserted = _auto_sync_for_request(request, repository, yahoo_service, bcb_service)
            db.commit()
            logger.info(
                "backtest_autosync_done symbol=%s attempted=%s rows_inserted=%s",
                request.symbol,
                synced_symbols,
                rows_inserted,
            )
        except (SQLAlchemyError, ValueError, RuntimeError) as sync_exc:
            db.rollback()
            logger.exception("backtest_autosync_failed symbol=%s", request.symbol)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to auto-sync prices for symbol {request.symbol.strip().upper()}: {sync_exc}",
            ) from sync_exc

        try:
            output = execute_backtest(
                request,
                repository,
                benchmark_symbols=_collect_benchmark_symbols(request),
            )
        except PriceDataNotFoundError as retry_exc:
            detail = f"{retry_exc} Automatic sync was attempted before this response."
            logger.warning("backtest_not_found symbol=%s detail=%s", request.symbol, detail)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=detail) from retry_exc
    except ValueError as exc:
        logger.warning("backtest_validation_error symbol=%s detail=%s", request.symbol, str(exc))
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    artifacts = output.artifacts

    try:
        model = build_backtest_run_model(artifacts)
        model = upsert_backtest_run_model(db, model)
        db.commit()
        db.refresh(model)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("backtest_persistence_failed symbol=%s", artifacts.symbol)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to persist backtest") from exc

    logger.info(
        "backtest_success id=%s symbol=%s equity_points=%s",
        model.id,
        artifacts.symbol,
        len(artifacts.equity_records),
    )

    indicator_payloads = [
        IndicatorSeries(
            name=indicator_record["name"],
            series=[IndicatorSeriesPoint.model_validate(record) for record in indicator_record["series"]],
            levels=indicator_record["levels"],
            placement=indicator_record["placement"],
        )
        for indicator_record in artifacts.indicators_records
    ]
    primary_indicator = next((item for item in indicator_payloads if item.placement == "separate"), None)
    if primary_indicator is None and indicator_payloads:
        primary_indicator = indicator_payloads[0]

    return BacktestResponse(
        backtest_id=model.id,
        metrics=artifacts.metrics,
        candles=[CandlePoint.model_validate(record) for record in artifacts.candles_records],
        equity_curve=[SeriesPoint.model_validate(record) for record in artifacts.equity_records],
        buy_and_hold=[SeriesPoint.model_validate(record) for record in artifacts.buy_and_hold_records],
        benchmarks=[
            BenchmarkSeries(
                symbol=benchmark["symbol"],
                equity_curve=[SeriesPoint.model_validate(record) for record in benchmark["equity_curve"]],
            )
            for benchmark in artifacts.benchmark_records
        ],
        returns=[SeriesPoint.model_validate(record) for record in artifacts.returns_records],
        positions=[SeriesPoint.model_validate(record) for record in artifacts.positions_records],
        signals=[SeriesPoint.model_validate(record) for record in artifacts.signals_records],
        shares=[SeriesPoint.model_validate(record) for record in artifacts.shares_records],
        indicators=indicator_payloads,
        indicator=primary_indicator,
        trades=[TradePoint.model_validate(record) for record in artifacts.trades_records],
    )


@router.get("/backtest/history", response_model=list[BacktestHistoryItemResponse])
def list_backtest_history(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    symbol: str | None = Query(default=None),
    strategy: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[BacktestHistoryItemResponse]:
    """List persisted backtest runs sorted by most recent first."""
    statement = select(BacktestRunModel).order_by(BacktestRunModel.created_at.desc()).offset(offset).limit(limit)

    if symbol:
        statement = statement.where(BacktestRunModel.symbol == symbol.strip().upper())
    if strategy:
        statement = statement.where(BacktestRunModel.strategy == strategy.strip().lower())

    rows = db.scalars(statement).all()

    items: list[BacktestHistoryItemResponse] = []
    for model in rows:
        metrics_raw = json.loads(model.metrics_json)
        metrics = {key: float(value) for key, value in metrics_raw.items()}
        items.append(
            BacktestHistoryItemResponse(
                backtest_id=model.id,
                symbol=model.symbol,
                strategy=model.strategy,
                created_at=model.created_at.isoformat(),
                metrics=metrics,
                inputs=_parse_run_inputs(model.parameters_json),
                report_available=_report_available(model),
            )
        )

    return items


@router.get("/backtest/{backtest_id}", response_model=BacktestHistoryDetailResponse)
def get_backtest_details(
    backtest_id: int,
    db: Session = Depends(get_db),
) -> BacktestHistoryDetailResponse:
    """Get detailed persisted backtest payload by ID."""
    statement = select(BacktestRunModel).where(BacktestRunModel.id == backtest_id)
    model = db.scalar(statement)

    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Backtest {backtest_id} not found")

    metrics_raw = json.loads(model.metrics_json)
    equity_raw = json.loads(model.equity_curve_json)
    returns_raw = json.loads(model.returns_json)
    positions_raw = json.loads(model.positions_json)
    trades_raw = json.loads(model.trades_json)

    return BacktestHistoryDetailResponse(
        backtest_id=model.id,
        symbol=model.symbol,
        strategy=model.strategy,
        created_at=model.created_at.isoformat(),
        metrics={key: float(value) for key, value in metrics_raw.items()},
        inputs=_parse_run_inputs(model.parameters_json),
        equity_curve=[SeriesPoint.model_validate(record) for record in equity_raw],
        returns=[SeriesPoint.model_validate(record) for record in returns_raw],
        positions=[SeriesPoint.model_validate(record) for record in positions_raw],
        trades=[TradePoint.model_validate(record) for record in trades_raw],
        report_available=_report_available(model),
    )


@router.get("/backtest/{backtest_id}/report", response_class=FileResponse)
def get_backtest_report(
    backtest_id: int,
    db: Session = Depends(get_db),
) -> FileResponse:
    """Generate or retrieve a QuantStats tear sheet for a persisted backtest run."""
    statement = select(BacktestRunModel).where(BacktestRunModel.id == backtest_id)
    model = db.scalar(statement)

    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Backtest {backtest_id} not found")

    if model.report_path:
        existing_report = Path(model.report_path)
        if existing_report.exists():
            return FileResponse(path=str(existing_report), media_type="text/html", filename=existing_report.name)

    result = load_backtest_result(model)
    reporter = QuantStatsReporter()
    output_path = Path(__file__).resolve().parents[2] / "backtest_reports" / f"backtest_{backtest_id}.html"

    try:
        generated_path = reporter.generate_tearsheet(result=result, output_path=str(output_path))
        model.report_path = str(generated_path)
        db.commit()
    except Exception as exc:  # pragma: no cover - external library integration
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate report for backtest {backtest_id}: {exc}",
        ) from exc

    return FileResponse(path=str(generated_path), media_type="text/html", filename=generated_path.name)
