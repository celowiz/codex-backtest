"""Didi Needle strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy
from app.strategies.moving_average_utils import compute_moving_average, normalize_ma_type


class DidiNeedleStrategy(Strategy):
    """Signal long or short from normalized short/long moving-average relationship."""

    def __init__(
        self,
        short_period: int = 3,
        base_period: int = 8,
        long_period: int = 20,
        ma_type: str = "sma",
        long_only: bool = True,
    ) -> None:
        self._short_period = self._validate_period("short_period", short_period)
        self._base_period = self._validate_period("base_period", base_period)
        self._long_period = self._validate_period("long_period", long_period)
        if not (self._short_period < self._base_period < self._long_period):
            raise ValueError("Periods must satisfy short_period < base_period < long_period.")

        self._ma_type = normalize_ma_type(ma_type)
        self._short_indicator_name = f"Didi Fast Needle ({self._short_period}/{self._base_period})"
        self._long_indicator_name = f"Didi Slow Needle ({self._long_period}/{self._base_period})"

        if not isinstance(long_only, bool):
            raise ValueError("long_only must be a boolean value.")
        self._long_only = long_only

    @staticmethod
    def _validate_period(name: str, value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer.")
        if value <= 1:
            raise ValueError(f"{name} must be greater than 1.")
        return value

    def _short_ma(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._short_period, ma_type=self._ma_type)

    def _base_ma(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._base_period, ma_type=self._ma_type)

    def _long_ma(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._long_period, ma_type=self._ma_type)

    def _normalized_needles(self, prices: pd.Series) -> tuple[pd.Series, pd.Series]:
        short_ma = self._short_ma(prices)
        base_ma = self._base_ma(prices)
        long_ma = self._long_ma(prices)
        safe_base = base_ma.replace(0.0, np.nan)
        short_needle = short_ma.div(safe_base)
        long_needle = long_ma.div(safe_base)
        return short_needle, long_needle

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}

        clean_prices = prices.astype(float)
        short_needle, long_needle = self._normalized_needles(clean_prices)
        return {
            self._short_indicator_name: short_needle,
            self._long_indicator_name: long_needle,
        }

    def indicator_levels(self) -> dict[str, float]:
        return {"parity": 1.0}

    def indicator_placements(self) -> dict[str, str]:
        return {
            self._short_indicator_name: "separate",
            self._long_indicator_name: "separate",
        }

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        short_needle, long_needle = self._normalized_needles(clean_prices)
        valid_mask = short_needle.notna() & long_needle.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (short_needle > long_needle), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (short_needle < long_needle), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (short_needle < long_needle), -1.0)

        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
