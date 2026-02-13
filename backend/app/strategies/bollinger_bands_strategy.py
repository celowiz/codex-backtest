"""Bollinger Bands strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy
from app.strategies.moving_average_utils import compute_moving_average, normalize_ma_type


class BollingerBandsStrategy(Strategy):
    """Signal mean reversion from Bollinger Band extremes."""

    def __init__(
        self,
        period: int = 20,
        std_dev_multiplier: float = 2.0,
        ma_type: str = "sma",
        long_only: bool = True,
    ) -> None:
        self._period = self._validate_period(period)
        self._std_dev_multiplier = self._validate_std_dev(std_dev_multiplier)
        self._ma_type = normalize_ma_type(ma_type)
        if not isinstance(long_only, bool):
            raise ValueError("long_only must be a boolean value.")
        self._long_only = long_only

        self._upper_name = f"Bollinger Upper ({self._period}, {self._std_dev_multiplier:g}x)"
        self._middle_name = f"Bollinger Mid {self._ma_type.upper()} ({self._period})"
        self._lower_name = f"Bollinger Lower ({self._period}, {self._std_dev_multiplier:g}x)"

    @staticmethod
    def _validate_period(value: int) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("period must be an integer.")
        if value <= 1:
            raise ValueError("period must be greater than 1.")
        return value

    @staticmethod
    def _validate_std_dev(value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError("std_dev_multiplier must be a number.")
        numeric = float(value)
        if numeric <= 0.0:
            raise ValueError("std_dev_multiplier must be greater than 0.")
        return numeric

    def _bands(self, prices: pd.Series) -> tuple[pd.Series, pd.Series, pd.Series]:
        middle = compute_moving_average(prices=prices, period=self._period, ma_type=self._ma_type)
        volatility = prices.rolling(window=self._period, min_periods=self._period).std(ddof=0)
        upper = middle + (volatility * self._std_dev_multiplier)
        lower = middle - (volatility * self._std_dev_multiplier)
        return upper, middle, lower

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}

        clean_prices = prices.astype(float)
        upper, middle, lower = self._bands(clean_prices)
        return {
            self._upper_name: upper,
            self._middle_name: middle,
            self._lower_name: lower,
        }

    def indicator_placements(self) -> dict[str, str]:
        return {
            self._upper_name: "overlay_price",
            self._middle_name: "overlay_price",
            self._lower_name: "overlay_price",
        }

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        upper, _, lower = self._bands(clean_prices)
        valid_mask = clean_prices.notna() & upper.notna() & lower.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (clean_prices < lower), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (clean_prices > upper), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (clean_prices > upper), -1.0)

        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
