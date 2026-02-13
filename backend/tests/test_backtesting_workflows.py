"""Unit tests for backtesting workflow helpers."""

from __future__ import annotations

import pandas as pd

from app.backtesting.workflows import compute_trade_constant_shares


def test_compute_trade_constant_shares_rounds_down_to_integer() -> None:
    """Shares should be integer and floor-rounded at each new position entry."""
    index = pd.date_range("2024-01-01", periods=5, freq="D")
    positions = pd.Series([0.0, 1.0, 1.0, -1.0, -1.0], index=index, dtype=float)
    equity_curve = pd.Series([1000.0, 1000.0, 1000.0, 975.0, 975.0], index=index, dtype=float)
    prices = pd.Series([40.0, 32.0, 33.0, 31.0, 30.0], index=index, dtype=float)

    shares = compute_trade_constant_shares(positions=positions, equity_curve=equity_curve, prices=prices)

    expected = pd.Series([0.0, 31.0, 31.0, -31.0, -31.0], index=index, dtype=float)
    pd.testing.assert_series_equal(shares, expected)
