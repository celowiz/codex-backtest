"""Backtesting domain models."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(slots=True)
class BacktestResult:
    """Container for full backtest outputs."""

    returns: pd.Series
    equity_curve: pd.Series
    positions: pd.Series
    trades: pd.DataFrame
    metrics: dict[str, float]
