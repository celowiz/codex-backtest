"""Portfolio-level vectorized calculations."""

from __future__ import annotations

import pandas as pd


def compute_daily_returns(prices: pd.Series) -> pd.Series:
    """Compute close-to-close returns."""
    clean_prices = prices.astype(float).sort_index()
    return clean_prices.pct_change().fillna(0.0)


def compute_equity_curve(returns: pd.Series, initial_capital: float) -> pd.Series:
    """Build compounded equity curve from daily returns."""
    return float(initial_capital) * (1.0 + returns).cumprod()


def compute_drawdown(equity_curve: pd.Series) -> pd.Series:
    """Compute drawdown as percentage from running equity high watermark."""
    running_max = equity_curve.cummax()
    return equity_curve.div(running_max).sub(1.0)
