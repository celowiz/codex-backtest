"""Domain entities used across market-data and signal boundaries."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal


@dataclass(slots=True)
class Asset:
    """Represents a tradable asset tracked by the system."""

    id: int | None
    symbol: str
    name: str
    created_at: datetime


@dataclass(slots=True)
class Price:
    """Represents a daily OHLCV price row for one asset."""

    id: int | None
    asset_id: int | None
    date: date
    open: float
    high: float
    low: float
    close: float
    adjusted_close: float
    volume: int


@dataclass(slots=True)
class MarketCandle:
    """Represents an OHLCV candle for one instrument at one timestamp."""

    symbol: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(slots=True)
class TradeSignal:
    """Represents a strategy output signal for an instrument."""

    symbol: str
    timestamp: datetime
    action: Literal["buy", "sell", "hold"]
    confidence: float

