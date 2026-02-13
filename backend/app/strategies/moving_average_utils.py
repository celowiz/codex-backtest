"""Shared moving-average utilities for strategy implementations."""

from __future__ import annotations

import numpy as np
import pandas as pd

_MOVING_AVERAGE_ALIASES = {
    "sma": "sma",
    "simple": "sma",
    "ema": "ema",
    "exponential": "ema",
    "ewma": "ema",
    "weighted_ewma": "weighted_ewma",
    "wma": "weighted_ewma",
}


def normalize_ma_type(ma_type: str) -> str:
    """Normalize moving-average type aliases to canonical names."""
    normalized = ma_type.strip().lower()
    canonical = _MOVING_AVERAGE_ALIASES.get(normalized)
    if canonical is None:
        accepted = ", ".join(sorted(set(_MOVING_AVERAGE_ALIASES.keys())))
        raise ValueError(f"Unsupported ma_type '{ma_type}'. Accepted values: {accepted}")
    return canonical


def compute_moving_average(prices: pd.Series, period: int, ma_type: str) -> pd.Series:
    """Compute moving average series from prices for the configured MA type."""
    canonical_type = normalize_ma_type(ma_type)
    clean_prices = prices.astype(float)

    if canonical_type == "sma":
        return clean_prices.rolling(window=period, min_periods=period).mean()
    if canonical_type == "ema":
        return clean_prices.ewm(span=period, min_periods=period, adjust=False).mean()

    weights = np.arange(1, period + 1, dtype=float)
    weights /= weights.sum()
    return clean_prices.rolling(window=period, min_periods=period).apply(lambda values: float(np.dot(values, weights)), raw=True)
