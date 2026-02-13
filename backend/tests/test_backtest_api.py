"""Integration tests for backtest API endpoint."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_market_data_repository, get_yahoo_market_data_service
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.base import Base
import app.infrastructure.db.models  # noqa: F401
from app.domain.entities import Price
from app.infrastructure.db.session import get_db
from app.infrastructure.repositories import SQLMarketDataRepository
from app.main import create_app
from app.services.yahoo_market_data_service import YahooMarketDataService


def _seed_prices(repository: SQLMarketDataRepository, symbol: str) -> None:
    start = date(2023, 1, 2)
    points: list[Price] = []

    for idx in range(260):
        current_date = start + timedelta(days=idx)
        if current_date.weekday() >= 5:
            continue

        base_price = 100.0 + (idx * 0.12) + (3.0 * np.sin(idx / 7.0))
        points.append(
            Price(
                id=None,
                asset_id=None,
                date=current_date,
                open=base_price,
                high=base_price * 1.01,
                low=base_price * 0.99,
                close=base_price,
                adjusted_close=base_price,
                volume=1_000_000,
            )
        )

    repository.save_prices(symbol, points)


def test_backtest_endpoint_returns_metrics_and_timeseries(tmp_path: Path) -> None:
    """POST /backtest should execute engine and return computed outputs, including trade logs."""
    db_path = tmp_path / "backtest_api_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()

    assert "backtest_id" in payload
    assert "metrics" in payload
    assert "candles" in payload
    assert "equity_curve" in payload
    assert "buy_and_hold" in payload
    assert "benchmarks" in payload
    assert "returns" in payload
    assert "positions" in payload
    assert "signals" in payload
    assert "shares" in payload
    assert "indicators" in payload
    assert "indicator" in payload
    assert "trades" in payload

    assert isinstance(payload["metrics"], dict)
    assert len(payload["candles"]) > 0
    assert len(payload["equity_curve"]) > 0
    assert len(payload["buy_and_hold"]) > 0
    assert len(payload["returns"]) > 0
    assert len(payload["positions"]) > 0
    assert len(payload["signals"]) > 0
    assert len(payload["shares"]) > 0
    assert isinstance(payload["indicators"], list)
    assert len(payload["indicators"]) > 0
    assert payload["indicators"][0]["placement"] == "separate"
    assert isinstance(payload["trades"], list)
    if payload["trades"]:
        trade = payload["trades"][0]
        assert "entry_date" in trade
        assert "exit_date" in trade
        assert "net_return" in trade
        assert "duration" in trade
        assert "position_type" in trade


def test_backtest_endpoint_runs_rule_blocks_strategy(tmp_path: Path) -> None:
    """POST /backtest should execute block-based rules and return indicator diagnostics."""
    db_path = tmp_path / "backtest_api_rule_blocks.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("AAPL", "Apple Inc.")
        _seed_prices(repository, "AAPL")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "AAPL",
                "strategy": "rule_blocks",
                "parameters": {
                    "entry_rule": {
                        "type": "group",
                        "operator": "AND",
                        "children": [
                            {
                                "type": "condition",
                                "left": {"type": "price", "field": "close"},
                                "comparator": ">",
                                "right": {"type": "indicator", "indicator": "sma", "params": {"period": 20}},
                            },
                            {
                                "type": "condition",
                                "left": {"type": "indicator", "indicator": "rsi", "params": {"period": 14}},
                                "comparator": "<",
                                "right": {"type": "number", "value": 70},
                            },
                        ],
                    },
                    "exit_rule": {
                        "type": "group",
                        "operator": "OR",
                        "children": [
                            {
                                "type": "condition",
                                "left": {"type": "price", "field": "close"},
                                "comparator": "<",
                                "right": {"type": "indicator", "indicator": "sma", "params": {"period": 20}},
                            },
                            {
                                "type": "condition",
                                "left": {"type": "indicator", "indicator": "rsi", "params": {"period": 14}},
                                "comparator": ">",
                                "right": {"type": "number", "value": 75},
                            },
                        ],
                    },
                    "long_only": True,
                },
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload["indicators"], list)
    assert len(payload["indicators"]) >= 2
    assert isinstance(payload["signals"], list)
    assert len(payload["signals"]) > 0


def test_backtest_shares_remain_constant_while_position_is_open(tmp_path: Path) -> None:
    """POST /backtest should keep shares fixed until position closes or flips direction."""
    db_path = tmp_path / "backtest_api_shares_constant.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "price_vs_ma",
                "parameters": {"period": 20, "ma_type": "sma"},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    shares = [float(point["value"]) for point in payload["shares"]]

    for idx in range(1, len(shares)):
        previous_value = shares[idx - 1]
        current_value = shares[idx]
        if previous_value == 0.0 or current_value == 0.0:
            continue
        if np.sign(previous_value) != np.sign(current_value):
            continue
        assert current_value == pytest.approx(previous_value)


def test_backtest_ma_crossover_returns_overlay_indicators(tmp_path: Path) -> None:
    """POST /backtest should mark MA crossover indicators for price overlay plotting."""
    db_path = tmp_path / "backtest_api_overlay_indicators.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "ma_crossover",
                "parameters": {"fast_period": 10, "slow_period": 30, "ma_type": "ema"},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    indicators = payload["indicators"]

    assert len(indicators) == 2
    assert all(item["placement"] == "overlay_price" for item in indicators)


def test_backtest_didi_indicator_warmup_is_null_and_signals_wait_for_valid_values(tmp_path: Path) -> None:
    """POST /backtest should preserve warm-up gaps as null and avoid warm-up signal generation."""
    db_path = tmp_path / "backtest_api_didi_warmup.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "didi_needle",
                "parameters": {"short_period": 3, "base_period": 8, "long_period": 20, "ma_type": "sma"},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    indicators = payload["indicators"]
    assert len(indicators) == 2

    fast_series = next(item for item in indicators if "Fast Needle" in item["name"])["series"]
    slow_series = next(item for item in indicators if "Slow Needle" in item["name"])["series"]

    assert fast_series[0]["value"] is None
    assert slow_series[0]["value"] is None

    first_slow_valid_index = next(
        index for index, point in enumerate(slow_series) if point["value"] is not None
    )
    assert first_slow_valid_index >= 19
    assert all(point["value"] is None for point in slow_series[:first_slow_valid_index])

    warmup_signals = payload["signals"][:first_slow_valid_index]
    assert all(point["value"] == 0.0 for point in warmup_signals)


def test_backtest_endpoint_applies_requested_date_range(tmp_path: Path) -> None:
    """POST /backtest should load only prices inside start_date/end_date bounds."""
    db_path = tmp_path / "backtest_api_date_range_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
                "start_date": "2023-03-01",
                "end_date": "2023-05-31",
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    equity_dates = [point["date"] for point in payload["equity_curve"]]

    assert equity_dates
    assert min(equity_dates) >= "2023-03-01"
    assert max(equity_dates) <= "2023-05-31"


def test_backtest_endpoint_rejects_inverted_date_range(tmp_path: Path) -> None:
    """POST /backtest should validate when start_date is after end_date."""
    db_path = tmp_path / "backtest_api_invalid_date_range.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
                "start_date": "2024-01-10",
                "end_date": "2024-01-01",
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 422
    assert "start_date must be before or equal to end_date" in response.text


def test_backtest_endpoint_resolves_b3_symbol_without_sa_suffix(tmp_path: Path) -> None:
    """POST /backtest should resolve PETR4 to PETR4.SA when local prices exist."""
    db_path = tmp_path / "backtest_api_b3_alias_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    payload = response.json()
    assert "backtest_id" in payload


def test_backtest_endpoint_returns_actionable_error_when_symbol_has_no_prices(tmp_path: Path) -> None:
    """POST /backtest should return actionable guidance when symbol is missing."""
    db_path = tmp_path / "backtest_api_missing_prices_test.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    class EmptyFrame:
        empty = True

    def fake_download(_: str, __: date | None, ___: date | None) -> EmptyFrame:
        return EmptyFrame()

    def override_get_yahoo_market_data_service(
        repository: MarketDataRepository = Depends(get_market_data_repository),
    ) -> YahooMarketDataService:
        return YahooMarketDataService(repository=repository, download_fn=fake_download)

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_yahoo_market_data_service] = override_get_yahoo_market_data_service

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 404
    assert "POST /assets/PETR4/sync" in response.json()["detail"]


def test_backtest_endpoint_auto_syncs_b3_symbol_and_succeeds(tmp_path: Path) -> None:
    """POST /backtest should auto-sync PETR4 via PETR4.SA and execute successfully."""
    pd = __import__("pandas")

    db_path = tmp_path / "backtest_api_autosync_b3.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    class EmptyFrame:
        empty = True

    download_calls: list[tuple[str, date | None, date | None]] = []

    def fake_download(symbol: str, start: date | None, end: date | None):
        download_calls.append((symbol, start, end))
        if symbol == "PETR4.SA":
            return pd.DataFrame(
                {
                    "Open": [10.0, 11.0, 12.0],
                    "High": [10.5, 11.5, 12.5],
                    "Low": [9.8, 10.8, 11.8],
                    "Close": [10.2, 11.2, 12.2],
                    "Adj Close": [10.1, 11.1, 12.1],
                    "Volume": [1000, 1500, 2000],
                },
                index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
            )
        return EmptyFrame()

    def fake_name_resolver(symbol: str) -> str:
        return "PETROBRAS PN" if symbol == "PETR4.SA" else symbol

    def override_get_yahoo_market_data_service(
        repository: MarketDataRepository = Depends(get_market_data_repository),
    ) -> YahooMarketDataService:
        return YahooMarketDataService(
            repository=repository,
            download_fn=fake_download,
            name_resolver=fake_name_resolver,
        )

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_yahoo_market_data_service] = override_get_yahoo_market_data_service

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
                "start_date": "2024-01-01",
                "end_date": "2024-01-04",
            },
        )

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        persisted = repository.get_prices("PETR4.SA")

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    assert len(persisted) == 3
    assert ("PETR4.SA", date(2024, 1, 1), date(2024, 1, 5)) in download_calls


def test_backtest_endpoint_backfills_missing_early_history_before_run(tmp_path: Path) -> None:
    """POST /backtest should sync missing early-range history when local data starts too late."""
    pd = __import__("pandas")

    db_path = tmp_path / "backtest_api_partial_coverage.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        partial_points = [
            Price(
                id=None,
                asset_id=None,
                date=day,
                open=34.0,
                high=35.0,
                low=33.5,
                close=34.4,
                adjusted_close=34.4,
                volume=1_000_000,
            )
            for day in (
                date(2026, 1, 13),
                date(2026, 1, 14),
                date(2026, 1, 15),
                date(2026, 1, 16),
                date(2026, 1, 19),
            )
        ]
        repository.save_prices("PETR4.SA", partial_points)
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    class EmptyFrame:
        empty = True

    download_calls: list[tuple[str, date | None, date | None]] = []

    def fake_download(symbol: str, start: date | None, end: date | None):
        download_calls.append((symbol, start, end))
        if symbol != "PETR4.SA":
            return EmptyFrame()

        business_days = pd.date_range("2024-01-02", "2026-02-12", freq="B")
        base = 20.0 + pd.Series(range(len(business_days)), dtype=float) * 0.03
        return pd.DataFrame(
            {
                "Open": base.values,
                "High": (base + 0.4).values,
                "Low": (base - 0.4).values,
                "Close": (base + 0.1).values,
                "Adj Close": (base + 0.1).values,
                "Volume": [1_500_000] * len(business_days),
            },
            index=business_days,
        )

    def override_get_yahoo_market_data_service(
        repository: MarketDataRepository = Depends(get_market_data_repository),
    ) -> YahooMarketDataService:
        return YahooMarketDataService(repository=repository, download_fn=fake_download)

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_yahoo_market_data_service] = override_get_yahoo_market_data_service

    with TestClient(app) as client:
        response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "ma_crossover",
                "parameters": {"fast_period": 50, "slow_period": 200, "ma_type": "sma", "long_only": True},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
                "benchmark_symbols": [],
                "start_date": "2024-02-12",
                "end_date": "2026-02-12",
            },
        )

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        persisted = repository.get_prices("PETR4.SA")

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    assert persisted
    assert min(price.date for price in persisted) <= date(2024, 2, 12)
    assert ("PETR4.SA", date(2024, 2, 12), date(2026, 2, 13)) in download_calls


def test_backtest_endpoint_supports_traditional_indicator_strategies(tmp_path: Path) -> None:
    """POST /backtest should execute traditional indicator strategies without errors."""
    db_path = tmp_path / "backtest_api_ma_strategies.db"
    test_engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    test_session_local = sessionmaker(bind=test_engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=test_engine)

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("PETR4.SA", "PETROBRAS PN")
        _seed_prices(repository, "PETR4.SA")
        session.commit()

    def override_get_db() -> Generator[Session, None, None]:
        db = test_session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        price_vs_ma_response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "price_vs_ma",
                "parameters": {"period": 20, "ma_type": "weighted_ewma", "long_only": False},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )
        crossover_response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "ma_crossover",
                "parameters": {"fast_period": 10, "slow_period": 30, "ma_type": "ema", "long_only": True},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )
        didi_response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "didi_needle",
                "parameters": {"short_period": 3, "base_period": 8, "long_period": 20, "ma_type": "sma"},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )
        macd_response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "macd",
                "parameters": {"fast_period": 12, "slow_period": 26, "signal_period": 9},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )
        bollinger_response = client.post(
            "/backtest",
            json={
                "symbol": "PETR4.SA",
                "strategy": "bollinger_bands",
                "parameters": {"period": 20, "std_dev_multiplier": 2.0, "ma_type": "sma"},
                "long_only": False,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
            },
        )

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert price_vs_ma_response.status_code == 200
    assert crossover_response.status_code == 200
    assert didi_response.status_code == 200
    assert macd_response.status_code == 200
    assert bollinger_response.status_code == 200
    assert isinstance(price_vs_ma_response.json()["backtest_id"], int)
    assert isinstance(crossover_response.json()["backtest_id"], int)
    assert isinstance(didi_response.json()["backtest_id"], int)
    assert isinstance(macd_response.json()["backtest_id"], int)
    assert isinstance(bollinger_response.json()["backtest_id"], int)
