"""Integration tests for strategy templates and backtest history endpoints."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.db.base import Base
import app.infrastructure.db.models  # noqa: F401
from app.domain.entities import Price
from app.infrastructure.repositories import SQLMarketDataRepository
from app.infrastructure.db.session import get_db
from app.main import create_app


def _seed_prices(repository: SQLMarketDataRepository, symbol: str) -> None:
    start = date(2023, 1, 2)
    points: list[Price] = []

    for idx in range(220):
        current_date = start + timedelta(days=idx)
        if current_date.weekday() >= 5:
            continue

        base_price = 100.0 + (idx * 0.11) + (2.5 * np.sin(idx / 6.0))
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
                volume=900_000,
            )
        )

    repository.save_prices(symbol, points)


def _build_test_client(tmp_path: Path) -> tuple[TestClient, sessionmaker[Session], Engine]:
    db_path = tmp_path / "history_strategies_api.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_path}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    session_local = sessionmaker(bind=engine, autocommit=False, autoflush=False, class_=Session)
    Base.metadata.create_all(bind=engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = session_local()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), session_local, engine


def test_strategy_templates_crud(tmp_path: Path) -> None:
    """Strategy templates should support create, list, update and delete operations."""
    client, _, engine = _build_test_client(tmp_path)

    with client:
        create_response = client.post(
            "/strategies/templates",
            json={
                "name": "RSI Conservative",
                "description": "RSI setup with tighter thresholds",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 35, "overbought": 65, "long_only": True},
            },
        )
        assert create_response.status_code == 201
        template = create_response.json()
        template_id = template["id"]

        list_response = client.get("/strategies/templates")
        assert list_response.status_code == 200
        templates = list_response.json()
        assert len(templates) == 1
        assert templates[0]["name"] == "RSI Conservative"

        update_response = client.put(
            f"/strategies/templates/{template_id}",
            json={
                "name": "RSI Aggressive",
                "description": "RSI setup with looser thresholds",
                "strategy": "rsi",
                "parameters": {"period": 9, "oversold": 25, "overbought": 75, "long_only": False},
            },
        )
        assert update_response.status_code == 200
        updated = update_response.json()
        assert updated["name"] == "RSI Aggressive"
        assert updated["parameters"]["period"] == 9

        delete_response = client.delete(f"/strategies/templates/{template_id}")
        assert delete_response.status_code == 204

        list_after_delete = client.get("/strategies/templates")
        assert list_after_delete.status_code == 200
        assert list_after_delete.json() == []

    engine.dispose()


def test_strategy_catalog_lists_traditional_indicator_strategies(tmp_path: Path) -> None:
    """Strategy catalog should include traditional indicators and parameter definitions."""
    client, _, engine = _build_test_client(tmp_path)

    with client:
        response = client.get("/strategies/catalog")
        assert response.status_code == 200
        payload = response.json()

        assert "rsi" in payload["strategies"]
        assert "price_vs_ma" in payload["strategies"]
        assert "ma_crossover" in payload["strategies"]
        assert "didi_needle" in payload["strategies"]
        assert "macd" in payload["strategies"]
        assert "bollinger_bands" in payload["strategies"]
        assert "rule_blocks" in payload["strategies"]

        definitions = {item["key"]: item for item in payload["definitions"]}
        assert definitions["price_vs_ma"]["label"]
        assert any(param["key"] == "ma_type" for param in definitions["price_vs_ma"]["parameters"])
        assert any(param["key"] == "fast_period" for param in definitions["ma_crossover"]["parameters"])
        assert any(param["key"] == "base_period" for param in definitions["didi_needle"]["parameters"])
        assert any(param["key"] == "signal_period" for param in definitions["macd"]["parameters"])
        assert any(param["key"] == "std_dev_multiplier" for param in definitions["bollinger_bands"]["parameters"])

    engine.dispose()


def test_backtest_history_list_and_details(tmp_path: Path) -> None:
    """History endpoints should return list and detail payloads for persisted runs."""
    client, session_local, engine = _build_test_client(tmp_path)

    with session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("AAPL", "Apple Inc.")
        _seed_prices(repository, "AAPL")
        session.commit()

    with client:
        run_response = client.post(
            "/backtest",
            json={
                "symbol": "AAPL",
                "strategy": "rsi",
                "parameters": {"period": 14, "oversold": 30, "overbought": 70},
                "long_only": True,
                "commission": 0.001,
                "slippage": 0.0005,
                "initial_capital": 100000,
                "benchmark_symbol": "SPY",
                "start_date": "2023-01-10",
                "end_date": "2023-10-10",
            },
        )
        assert run_response.status_code == 200
        backtest_id = int(run_response.json()["backtest_id"])

        history_response = client.get("/backtest/history")
        assert history_response.status_code == 200
        history = history_response.json()
        assert len(history) == 1
        assert history[0]["backtest_id"] == backtest_id
        assert history[0]["symbol"] == "AAPL"
        assert history[0]["inputs"]["commission"] == 0.001

        detail_response = client.get(f"/backtest/{backtest_id}")
        assert detail_response.status_code == 200
        detail = detail_response.json()
        assert detail["backtest_id"] == backtest_id
        assert detail["inputs"]["commission"] == 0.001
        assert detail["inputs"]["slippage"] == 0.0005
        assert detail["inputs"]["initial_capital"] == 100000
        assert detail["inputs"]["start_date"] == "2023-01-10"
        assert detail["inputs"]["end_date"] == "2023-10-10"
        assert isinstance(detail["equity_curve"], list)
        assert isinstance(detail["metrics"], dict)

    engine.dispose()


def test_backtest_history_overwrites_duplicate_inputs(tmp_path: Path) -> None:
    """Identical backtest inputs should overwrite previous history entry instead of duplicating it."""
    client, session_local, engine = _build_test_client(tmp_path)

    with session_local() as session:
        repository = SQLMarketDataRepository(session)
        repository.create_asset("AAPL", "Apple Inc.")
        _seed_prices(repository, "AAPL")
        session.commit()

    request_payload = {
        "symbol": "AAPL",
        "strategy": "rsi",
        "parameters": {"period": 14, "oversold": 30, "overbought": 70},
        "long_only": True,
        "commission": 0.001,
        "slippage": 0.0005,
        "initial_capital": 100000,
        "start_date": "2023-01-10",
        "end_date": "2023-10-10",
    }

    with client:
        first_response = client.post("/backtest", json=request_payload)
        second_response = client.post("/backtest", json=request_payload)

        assert first_response.status_code == 200
        assert second_response.status_code == 200

        first_backtest_id = int(first_response.json()["backtest_id"])
        second_backtest_id = int(second_response.json()["backtest_id"])
        assert second_backtest_id == first_backtest_id

        history_response = client.get("/backtest/history")
        assert history_response.status_code == 200
        history = history_response.json()
        assert len(history) == 1
        assert history[0]["backtest_id"] == first_backtest_id

    engine.dispose()
