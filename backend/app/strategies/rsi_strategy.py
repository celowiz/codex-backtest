"""RSI strategy implementation."""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.strategies.base import Strategy


class RSIStrategy(Strategy):
    """RSI-based strategy supporting long-only and long/short operation."""

    def __init__(
        self,
        period: int = 14,
        oversold: float = 30.0,
        overbought: float = 70.0,
        long_only: bool = True,
    ) -> None:
        self._period = self._validate_period(period)
        self._oversold = self._validate_level(name="oversold", value=oversold)
        self._overbought = self._validate_level(name="overbought", value=overbought)
        self._indicator_name = "RSI"
        if self._oversold >= self._overbought:
            raise ValueError("oversold must be lower than overbought.")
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

    @staticmethod
    def _validate_level(name: str, value: float) -> float:
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise ValueError(f"{name} must be a number.")
        numeric = float(value)
        if numeric < 0.0 or numeric > 100.0:
            raise ValueError(f"{name} must be between 0 and 100.")
        return numeric

    def _compute_rsi(self, prices: pd.Series) -> pd.Series:
        delta = prices.diff()
        gains = delta.clip(lower=0.0)
        losses = -delta.clip(upper=0.0)

        alpha = 1.0 / float(self._period)
        avg_gain = gains.ewm(alpha=alpha, min_periods=self._period, adjust=False).mean()
        avg_loss = losses.ewm(alpha=alpha, min_periods=self._period, adjust=False).mean()

        gain_values = avg_gain.to_numpy(dtype=float)
        loss_values = avg_loss.to_numpy(dtype=float)

        rs_values = np.divide(
            gain_values,
            loss_values,
            out=np.zeros_like(gain_values, dtype=float),
            where=loss_values != 0.0,
        )
        rsi_values = 100.0 - (100.0 / (1.0 + rs_values))

        no_movement = (gain_values == 0.0) & (loss_values == 0.0)
        only_gains = (loss_values == 0.0) & (gain_values > 0.0)
        rsi_values = np.where(no_movement, 50.0, rsi_values)
        rsi_values = np.where(only_gains, 100.0, rsi_values)

        return pd.Series(rsi_values, index=prices.index, dtype=float)

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}
        clean_prices = prices.astype(float)
        return {self._indicator_name: self._compute_rsi(clean_prices)}

    def indicator_levels(self) -> dict[str, float]:
        return {"oversold": self._oversold, "overbought": self._overbought}

    def indicator_placements(self) -> dict[str, str]:
        return {self._indicator_name: "separate"}

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        rsi = self._compute_rsi(clean_prices)
        valid_mask = rsi.notna()

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(valid_mask & (rsi <= self._oversold), 1.0)
        if self._long_only:
            signal_events = signal_events.mask(valid_mask & (rsi >= self._overbought), 0.0)
        else:
            signal_events = signal_events.mask(valid_mask & (rsi >= self._overbought), -1.0)

        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
