"""Unit tests for vectorized backtesting engine."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.backtesting.engine import VectorizedBacktestEngine
from app.domain.interfaces import Strategy


class DummySMAStrategy(Strategy):
    """Test strategy based on moving-average crossover signals."""

    def __init__(self, short_window: int = 5, long_window: int = 20) -> None:
        self._short_window = short_window
        self._long_window = long_window

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        short_ma = prices.rolling(self._short_window, min_periods=self._short_window).mean()
        long_ma = prices.rolling(self._long_window, min_periods=self._long_window).mean()
        signals = pd.Series(0.0, index=prices.index)
        signals = signals.mask(short_ma > long_ma, 1.0)
        signals = signals.mask(short_ma < long_ma, -1.0)
        return signals.fillna(0.0)


def test_vectorized_engine_outputs_complete_backtest_result() -> None:
    """Backtest should produce aligned series, trade log, and metrics without NaNs."""
    dates = pd.date_range("2023-01-02", periods=280, freq="B")
    trend = np.linspace(0.0, 20.0, len(dates))
    oscillation = 4.0 * np.sin(np.linspace(0.0, 30.0, len(dates)))
    prices = pd.Series(100.0 + trend + oscillation, index=dates)

    engine = VectorizedBacktestEngine()
    result = engine.run(
        prices=prices,
        strategy=DummySMAStrategy(short_window=5, long_window=30),
        initial_capital=100000.0,
        commission=0.001,
        slippage=0.0005,
    )

    assert len(result.equity_curve) == len(prices)
    assert len(result.returns) == len(prices)
    assert len(result.positions) == len(prices)

    assert not result.equity_curve.isna().any()
    assert not result.returns.isna().any()
    assert not result.positions.isna().any()

    assert not result.trades.empty

    expected_metrics = {
        "total_return",
        "cagr",
        "sharpe_ratio",
        "sortino_ratio",
        "max_drawdown",
        "volatility",
        "calmar_ratio",
        "win_rate",
        "profit_factor",
    }
    assert expected_metrics.issubset(result.metrics.keys())

    for metric_name in expected_metrics:
        assert np.isfinite(result.metrics[metric_name])
