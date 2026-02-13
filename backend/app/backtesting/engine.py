"""Vectorized single-asset backtesting engine."""

from __future__ import annotations

import pandas as pd

from app.backtesting.execution import (
    compute_positions,
    compute_transaction_costs,
    extract_trade_log,
    normalize_signals,
)
from app.backtesting.metrics import calculate_metrics
from app.backtesting.models import BacktestResult
from app.backtesting.portfolio import compute_daily_returns, compute_drawdown, compute_equity_curve
from app.domain.interfaces import BacktestEngine, Strategy


class VectorizedBacktestEngine(BacktestEngine):
    """Run a long/short vectorized backtest with trading frictions."""

    def run(
        self,
        prices: pd.Series,
        strategy: Strategy,
        initial_capital: float,
        commission: float = 0.0,
        slippage: float = 0.0,
        benchmark_returns: pd.Series | None = None,
    ) -> BacktestResult:
        if prices.empty:
            raise ValueError("Prices series cannot be empty for backtesting.")
        if initial_capital <= 0.0:
            raise ValueError("Initial capital must be greater than zero.")

        clean_prices = prices.astype(float).sort_index()
        daily_returns = compute_daily_returns(clean_prices)

        raw_signals = strategy.generate_signals(clean_prices)
        signals = normalize_signals(raw_signals, clean_prices.index)
        positions = compute_positions(signals)

        gross_returns = positions * daily_returns
        trading_costs = compute_transaction_costs(positions, commission, slippage)
        net_returns = gross_returns - trading_costs
        cumulative_returns = (1.0 + net_returns).cumprod().sub(1.0)

        equity_curve = compute_equity_curve(net_returns, initial_capital)
        drawdown = compute_drawdown(equity_curve)
        trades = extract_trade_log(clean_prices, positions, commission, slippage)

        metrics = calculate_metrics(
            returns=net_returns,
            equity_curve=equity_curve,
            drawdown=drawdown,
            trades=trades,
            benchmark_returns=benchmark_returns,
        )
        metrics["cumulative_return"] = float(cumulative_returns.iloc[-1]) if not cumulative_returns.empty else 0.0

        # TODO: Extend engine to support multi-asset portfolios.
        # TODO: Add configurable position sizing models.
        # TODO: Add a dedicated risk management module.
        # TODO: Add walk-forward validation orchestration.
        # TODO: Integrate Optuna-based parameter optimization.
        # TODO: Implement an event-driven execution engine variant.
        return BacktestResult(
            returns=net_returns,
            equity_curve=equity_curve,
            positions=positions,
            trades=trades,
            metrics=metrics,
        )
