"""MACD strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy


class MACDStrategy(Strategy):
    """Signal long or short based on MACD line versus signal line."""

    def __init__(
        self,
        fast_period: int = 12,
        slow_period: int = 26,
        signal_period: int = 9,
        long_only: bool = True,
    ) -> None:
        self._fast_period = self._validate_period("fast_period", fast_period)
        self._slow_period = self._validate_period("slow_period", slow_period)
        self._signal_period = self._validate_period("signal_period", signal_period)
        if self._fast_period >= self._slow_period:
            raise ValueError("fast_period must be lower than slow_period.")
        if not isinstance(long_only, bool):
            raise ValueError("long_only must be a boolean value.")
        self._long_only = long_only

        self._macd_name = "MACD Line"
        self._signal_name = "Signal Line"
        self._histogram_name = "MACD Histogram"

    @staticmethod
    def _validate_period(name: str, value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} must be an integer.")
        if value <= 1:
            raise ValueError(f"{name} must be greater than 1.")
        return value

    def _macd_components(self, prices: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
        ema_fast = prices.ewm(span=self._fast_period, min_periods=self._fast_period, adjust=False).mean()
        ema_slow = prices.ewm(span=self._slow_period, min_periods=self._slow_period, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(
            span=self._signal_period,
            min_periods=self._signal_period,
            adjust=False,
        ).mean()
        histogram = macd_line - signal_line
        return macd_line, signal_line, histogram

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}

        clean_prices = prices.astype(float)
        macd_line, signal_line, histogram = self._macd_components(clean_prices)
        return {
            self._macd_name: macd_line,
            self._signal_name: signal_line,
            self._histogram_name: histogram,
        }

    def indicator_levels(self) -> dict[str, float]:
        return {"zero": 0.0}

    def indicator_placements(self) -> dict[str, str]:
        return {
            self._macd_name: "separate",
            self._signal_name: "separate",
            self._histogram_name: "separate",
        }

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        macd_line, signal_line, _ = self._macd_components(clean_prices)
        valid_mask = macd_line.notna() & signal_line.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (macd_line > signal_line), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (macd_line < signal_line), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (macd_line < signal_line), -1.0)

        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
