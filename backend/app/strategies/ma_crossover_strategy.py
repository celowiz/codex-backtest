"""Moving-average crossover strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy
from app.strategies.moving_average_utils import compute_moving_average, normalize_ma_type


class MovingAverageCrossoverStrategy(Strategy):
    """Signal long or short based on fast/slow moving-average crossover state."""

    def __init__(
        self,
        fast_period: int = 10,
        slow_period: int = 30,
        ma_type: str = "sma",
        long_only: bool = True,
    ) -> None:
        self._fast_period = self._validate_period("fast_period", fast_period)
        self._slow_period = self._validate_period("slow_period", slow_period)
        if self._fast_period >= self._slow_period:
            raise ValueError("fast_period must be lower than slow_period.")
        self._ma_type = normalize_ma_type(ma_type)
        self._fast_indicator_name = f"Fast {self._ma_type.upper()} MA ({self._fast_period})"
        self._slow_indicator_name = f"Slow {self._ma_type.upper()} MA ({self._slow_period})"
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

    def _fast_ma(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._fast_period, ma_type=self._ma_type)

    def _slow_ma(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._slow_period, ma_type=self._ma_type)

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}
        clean_prices = prices.astype(float)
        fast_ma = self._fast_ma(clean_prices)
        slow_ma = self._slow_ma(clean_prices)
        return {
            self._fast_indicator_name: fast_ma,
            self._slow_indicator_name: slow_ma,
        }

    def indicator_placements(self) -> dict[str, str]:
        return {
            self._fast_indicator_name: "overlay_price",
            self._slow_indicator_name: "overlay_price",
        }

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        fast_ma = self._fast_ma(clean_prices)
        slow_ma = self._slow_ma(clean_prices)
        valid_mask = fast_ma.notna() & slow_ma.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (fast_ma > slow_ma), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (fast_ma < slow_ma), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (fast_ma < slow_ma), -1.0)
        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
