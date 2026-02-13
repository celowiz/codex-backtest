"""Backtesting base contracts for future concrete engines."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from app.backtesting.models import BacktestResult
from app.domain.interfaces import Strategy


class BacktestingService(ABC):
    """Base service contract for backtesting orchestration."""

    @abstractmethod
    def execute(
        self,
        prices: pd.Series,
        strategy: Strategy,
        initial_capital: float,
        commission: float = 0.0,
        slippage: float = 0.0,
        benchmark_returns: pd.Series | None = None,
    ) -> BacktestResult:
        """Execute a backtest using a vectorized price series."""


# TODO: Integrate Optuna optimization loops for hyperparameter search.
