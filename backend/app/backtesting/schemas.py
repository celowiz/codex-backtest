"""Typed request schemas for backtesting workflows."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field, model_validator


class BacktestExecutionRequest(BaseModel):
    """Input payload for executing a backtest run."""

    symbol: str = Field(min_length=1)
    strategy: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    long_only: bool | None = Field(default=None)
    commission: float = Field(default=0.0, ge=0.0)
    slippage: float = Field(default=0.0, ge=0.0)
    initial_capital: float = Field(default=100000.0, gt=0.0)
    benchmark_symbol: str | None = Field(default=None)
    benchmark_symbols: list[str] | None = Field(default=None)
    start_date: date | None = Field(default=None)
    end_date: date | None = Field(default=None)

    @model_validator(mode="after")
    def validate_date_range(self) -> BacktestExecutionRequest:
        """Ensure date range bounds are chronologically valid."""
        if self.start_date is not None and self.end_date is not None and self.start_date > self.end_date:
            raise ValueError("start_date must be before or equal to end_date")
        return self
