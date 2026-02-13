"""Base signal-processing contracts for future implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Sequence

from app.domain.entities import TradeSignal


class SignalProcessor(ABC):
    """Base contract for signal normalization and validation."""

    @abstractmethod
    def normalize(self, signals: Sequence[TradeSignal]) -> Sequence[TradeSignal]:
        """Normalize raw strategy signals before execution."""


# TODO: Add WebSocket publication hooks for real-time signal fan-out.
