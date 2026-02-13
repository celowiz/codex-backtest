"""Integration tests for asset sync endpoint."""

from __future__ import annotations

from collections.abc import Generator
from datetime import date
from pathlib import Path

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_market_data_repository, get_yahoo_market_data_service
from app.domain.interfaces import MarketDataRepository
from app.infrastructure.db.base import Base
import app.infrastructure.db.models  # noqa: F401
from app.infrastructure.db.session import get_db
from app.infrastructure.repositories import SQLMarketDataRepository
from app.main import create_app
from app.services.yahoo_market_data_service import YahooMarketDataService

pd = pytest.importorskip("pandas")


@pytest.fixture
def integration_client(tmp_path: Path) -> Generator[tuple[TestClient, sessionmaker[Session]], None, None]:
    """Provide a FastAPI test client with isolated sqlite database and mocked Yahoo provider."""
    db_path = tmp_path / "market_data_test.db"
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

    def fake_download(_: str, __: date | None, ___: date | None):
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
        yield client, test_session_local

    app.dependency_overrides.clear()
    test_engine.dispose()


def test_sync_endpoint_is_incremental_and_avoids_duplicates(
    integration_client: tuple[TestClient, sessionmaker[Session]],
) -> None:
    """Syncing the same symbol twice should not duplicate existing dates."""
    client, session_factory = integration_client

    first_response = client.post("/assets/PETR4.SA/sync")
    assert first_response.status_code == 200
    assert first_response.json() == {
        "symbol": "PETR4.SA",
        "rows_inserted": 3,
        "last_date": "2024-01-04",
    }

    second_response = client.post("/assets/PETR4.SA/sync")
    assert second_response.status_code == 200
    assert second_response.json() == {
        "symbol": "PETR4.SA",
        "rows_inserted": 0,
        "last_date": "2024-01-04",
    }

    with session_factory() as session:
        repository = SQLMarketDataRepository(session)
        asset = repository.get_asset_by_symbol("PETR4.SA")
        prices = repository.get_prices("PETR4.SA")

    assert asset is not None
    assert len(prices) == 3
    assert len({price.date for price in prices}) == 3


def test_sync_endpoint_updates_existing_candle_when_provider_revises_values(tmp_path: Path) -> None:
    """Second sync should update already-saved dates when provider data changes."""
    db_path = tmp_path / "market_data_revisions_test.db"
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

    first_frame = pd.DataFrame(
        {
            "Open": [10.0, 11.0, 11.0],
            "High": [10.5, 11.5, 11.0],
            "Low": [9.8, 10.8, 11.0],
            "Close": [10.2, 11.2, 12.2],
            "Adj Close": [10.1, 11.1, 12.1],
            "Volume": [1000, 1500, 1000],
        },
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )
    second_frame = pd.DataFrame(
        {
            "Open": [10.0, 11.0, 12.0],
            "High": [10.5, 11.5, 12.5],
            "Low": [9.8, 10.8, 11.8],
            "Close": [10.2, 11.2, 12.2],
            "Adj Close": [10.1, 11.1, 12.1],
            "Volume": [1000, 1500, 2500],
        },
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )
    download_calls = 0

    def fake_download(_: str, __: date | None, ___: date | None):
        nonlocal download_calls
        download_calls += 1
        return first_frame if download_calls == 1 else second_frame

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
        first_response = client.post("/assets/PETR4.SA/sync")
        second_response = client.post("/assets/PETR4.SA/sync")

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        prices = repository.get_prices("PETR4.SA")

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert first_response.json()["rows_inserted"] == 3
    assert second_response.json()["rows_inserted"] == 0
    assert len(prices) == 3
    by_date = {price.date: price for price in prices}
    revised = by_date[date(2024, 1, 4)]
    assert revised.open == pytest.approx(12.0)
    assert revised.high == pytest.approx(12.5)
    assert revised.low == pytest.approx(11.8)
    assert revised.close == pytest.approx(12.2)
    assert revised.volume == 2500


def test_sync_endpoint_skips_malformed_zero_ohlc_rows(tmp_path: Path) -> None:
    """Malformed rows with zero OHLC/volume but positive close should not be persisted."""
    db_path = tmp_path / "market_data_malformed_rows_test.db"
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

    frame = pd.DataFrame(
        {
            "Open": [10.0, 11.0, 0.0],
            "High": [10.5, 11.5, 0.0],
            "Low": [9.8, 10.8, 0.0],
            "Close": [10.2, 11.2, 12.2],
            "Adj Close": [10.1, 11.1, 12.1],
            "Volume": [1000, 1500, 0],
        },
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )

    def fake_download(_: str, __: date | None, ___: date | None):
        return frame

    def override_get_yahoo_market_data_service(
        repository: MarketDataRepository = Depends(get_market_data_repository),
    ) -> YahooMarketDataService:
        return YahooMarketDataService(repository=repository, download_fn=fake_download)

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_yahoo_market_data_service] = override_get_yahoo_market_data_service

    with TestClient(app) as client:
        response = client.post("/assets/PETR4.SA/sync")

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        prices = repository.get_prices("PETR4.SA")

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    assert response.json()["rows_inserted"] == 2
    assert [price.date.isoformat() for price in prices] == ["2024-01-02", "2024-01-03"]


def test_sync_endpoint_skips_all_zero_rows(tmp_path: Path) -> None:
    """Rows with OHLC, adjusted close and volume all equal to zero should be ignored."""
    db_path = tmp_path / "market_data_all_zero_rows_test.db"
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

    frame = pd.DataFrame(
        {
            "Open": [10.0, 0.0, 12.0],
            "High": [10.5, 0.0, 12.5],
            "Low": [9.8, 0.0, 11.8],
            "Close": [10.2, 0.0, 12.2],
            "Adj Close": [10.1, 0.0, 12.1],
            "Volume": [1000, 0, 2200],
        },
        index=pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
    )

    def fake_download(_: str, __: date | None, ___: date | None):
        return frame

    def override_get_yahoo_market_data_service(
        repository: MarketDataRepository = Depends(get_market_data_repository),
    ) -> YahooMarketDataService:
        return YahooMarketDataService(repository=repository, download_fn=fake_download)

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_yahoo_market_data_service] = override_get_yahoo_market_data_service

    with TestClient(app) as client:
        response = client.post("/assets/PETR4.SA/sync")

    with test_session_local() as session:
        repository = SQLMarketDataRepository(session)
        prices = repository.get_prices("PETR4.SA")

    app.dependency_overrides.clear()
    test_engine.dispose()

    assert response.status_code == 200
    assert response.json()["rows_inserted"] == 2
    assert [price.date.isoformat() for price in prices] == ["2024-01-02", "2024-01-04"]
