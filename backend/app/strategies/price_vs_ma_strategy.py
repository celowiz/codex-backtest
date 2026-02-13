"""Price versus moving-average strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy
from app.strategies.moving_average_utils import compute_moving_average, normalize_ma_type


class PriceVsMAStrategy(Strategy):
    """Signal long or short based on price relative to a selected moving average."""

    def __init__(self, period: int = 20, ma_type: str = "sma", long_only: bool = True) -> None:
        self._period = self._validate_period(period)
        self._ma_type = normalize_ma_type(ma_type)
        self._indicator_name = f"{self._ma_type.upper()} MA ({self._period})"
        if not isinstance(long_only, bool):
            raise ValueError("long_only must be a boolean value.")
        self._long_only = long_only

    @staticmethod
    def _validate_period(period: int) -> int:
        if isinstance(period, bool) or not isinstance(period, int):
            raise ValueError("period must be an integer.")
        if period <= 1:
            raise ValueError("period must be greater than 1.")
        return period

    def _moving_average(self, prices: pd.Series) -> pd.Series:
        return compute_moving_average(prices=prices, period=self._period, ma_type=self._ma_type)

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}
        clean_prices = prices.astype(float)
        moving_average = self._moving_average(clean_prices)
        return {self._indicator_name: moving_average}

    def indicator_placements(self) -> dict[str, str]:
        return {self._indicator_name: "overlay_price"}

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        moving_average = self._moving_average(clean_prices)
        valid_mask = clean_prices.notna() & moving_average.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (clean_prices > moving_average), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (clean_prices < moving_average), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (clean_prices < moving_average), -1.0)
        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
