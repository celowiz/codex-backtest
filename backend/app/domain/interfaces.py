"""Domain interfaces defining architecture contracts."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import Sequence

import pandas as pd

from app.backtesting.models import BacktestResult
from app.domain.entities import Asset, Price
from app.strategies.base import Strategy


class MarketDataRepository(ABC):
    """Abstract repository interface for market data persistence and retrieval."""

    @abstractmethod
    def get_asset_by_symbol(self, symbol: str) -> Asset | None:
        """Return an asset by its symbol, if it exists."""

    @abstractmethod
    def create_asset(self, symbol: str, name: str) -> Asset:
        """Create and persist a new asset."""

    @abstractmethod
    def get_latest_price_date(self, symbol: str) -> date | None:
        """Return the most recent persisted trading date for a symbol."""

    @abstractmethod
    def get_earliest_price_date(self, symbol: str) -> date | None:
        """Return the oldest persisted trading date for a symbol."""

    @abstractmethod
    def save_prices(self, symbol: str, prices: Sequence[Price]) -> int:
        """Persist price rows for a symbol and return number of inserted rows."""

    @abstractmethod
    def get_prices(
        self,
        symbol: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> Sequence[Price]:
        """Return persisted prices for a symbol between optional date bounds."""


class BacktestEngine(ABC):
    """Abstract engine interface for simulating strategy performance."""

    @abstractmethod
    def run(
        self,
        prices: pd.Series,
        strategy: Strategy,
        initial_capital: float,
        commission: float = 0.0,
        slippage: float = 0.0,
        benchmark_returns: pd.Series | None = None,
    ) -> BacktestResult:
        """Run a backtest and return full performance outputs."""
