"""Execution and trade-tracking utilities for vectorized backtests."""

from __future__ import annotations

import numpy as np
import pandas as pd


TRADE_LOG_COLUMNS = [
    "entry_date",
    "exit_date",
    "position_type",
    "gross_return",
    "net_return",
    "duration",
]


def normalize_signals(signals: pd.Series, index: pd.Index) -> pd.Series:
    """Normalize strategy outputs into {-1, 0, 1} aligned to price index."""
    aligned = signals.reindex(index).fillna(0.0).astype(float)
    normalized = np.sign(aligned)
    return pd.Series(normalized, index=index, dtype=float)


def compute_positions(signals: pd.Series) -> pd.Series:
    """Shift signals by one bar to avoid lookahead bias."""
    return signals.shift(1).fillna(0.0).astype(float)


def compute_transaction_costs(positions: pd.Series, commission: float, slippage: float) -> pd.Series:
    """Apply transaction costs based on position turnover."""
    turnover = positions.diff().abs().fillna(positions.abs())
    return turnover * float(commission + slippage)


def extract_trade_log(
    prices: pd.Series,
    positions: pd.Series,
    commission: float,
    slippage: float,
) -> pd.DataFrame:
    """Extract trade-level long/short entries and exits from position runs."""
    if prices.empty:
        return pd.DataFrame(columns=TRADE_LOG_COLUMNS)

    aligned_prices = prices.astype(float).reindex(positions.index)
    aligned_positions = positions.fillna(0.0).astype(float)

    entries = (aligned_positions != 0.0) & (aligned_positions != aligned_positions.shift(1, fill_value=0.0))
    exits = (aligned_positions != 0.0) & (aligned_positions != aligned_positions.shift(-1, fill_value=0.0))

    entry_frame = pd.DataFrame(
        {
            "entry_date": pd.to_datetime(aligned_positions.index[entries]),
            "entry_price": aligned_prices[entries].to_numpy(dtype=float),
            "position": aligned_positions[entries].to_numpy(dtype=float),
        }
    )
    exit_frame = pd.DataFrame(
        {
            "exit_date": pd.to_datetime(aligned_positions.index[exits]),
            "exit_price": aligned_prices[exits].to_numpy(dtype=float),
        }
    )

    trade_count = min(len(entry_frame), len(exit_frame))
    if trade_count == 0:
        return pd.DataFrame(columns=TRADE_LOG_COLUMNS)

    entry_frame = entry_frame.iloc[:trade_count].reset_index(drop=True)
    exit_frame = exit_frame.iloc[:trade_count].reset_index(drop=True)

    position_values = entry_frame["position"].to_numpy(dtype=float)
    entry_price_values = entry_frame["entry_price"].to_numpy(dtype=float)
    exit_price_values = exit_frame["exit_price"].to_numpy(dtype=float)

    gross_return = np.where(
        position_values > 0.0,
        (exit_price_values / entry_price_values) - 1.0,
        (entry_price_values / exit_price_values) - 1.0,
    )

    roundtrip_cost = 2.0 * float(commission + slippage)
    net_return = gross_return - roundtrip_cost

    durations = (exit_frame["exit_date"] - entry_frame["entry_date"]).dt.days + 1

    trades = pd.DataFrame(
        {
            "entry_date": entry_frame["entry_date"],
            "exit_date": exit_frame["exit_date"],
            "position_type": np.where(position_values > 0.0, "long", "short"),
            "gross_return": gross_return,
            "net_return": net_return,
            "duration": durations.astype(int),
        }
    )

    return trades
