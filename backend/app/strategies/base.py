"""Strategy base contract for pluggable signal generation."""

from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd


class Strategy(ABC):
    """Abstract strategy interface for vectorized signal generation."""

    @abstractmethod
    def generate_signals(self, prices: pd.Series) -> pd.Series:
        """Return {-1, 0, 1} signals aligned with the provided price index."""

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        """Return strategy-specific indicator series keyed by indicator name."""
        return {}

    def indicator_levels(self) -> dict[str, float]:
        """Return strategy-specific constant levels for chart overlays."""
        return {}

    def indicator_placements(self) -> dict[str, str]:
        """Return indicator placement keyed by series name.

        Supported placements:
        - "overlay_price": render over the price/candlestick subplot.
        - "separate": render in a dedicated indicator subplot.
        """
        return {}
