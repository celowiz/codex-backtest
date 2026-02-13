"""Unit tests for block-based composable strategy."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.strategies.registry import StrategyRegistry
from app.strategies.rule_blocks_strategy import RuleBlocksStrategy


def _build_prices() -> pd.Series:
    dates = pd.date_range("2023-01-02", periods=260, freq="B")
    trend = np.linspace(0.0, 16.0, len(dates))
    wave = 5.0 * np.sin(np.linspace(0.0, 26.0, len(dates)))
    return pd.Series(100.0 + trend + wave, index=dates, dtype=float)


def test_rule_blocks_strategy_generates_long_only_signals() -> None:
    prices = _build_prices()
    strategy = RuleBlocksStrategy(
        entry_rule={
            "type": "group",
            "operator": "AND",
            "children": [
                {
                    "type": "condition",
                    "left": {"type": "price", "field": "close"},
                    "comparator": ">",
                    "right": {"type": "indicator", "indicator": "sma", "params": {"period": 20}},
                },
                {
                    "type": "condition",
                    "left": {"type": "indicator", "indicator": "rsi", "params": {"period": 14}},
                    "comparator": "<",
                    "right": {"type": "number", "value": 70},
                },
            ],
        },
        exit_rule={
            "type": "group",
            "operator": "OR",
            "children": [
                {
                    "type": "condition",
                    "left": {"type": "price", "field": "close"},
                    "comparator": "<",
                    "right": {"type": "indicator", "indicator": "sma", "params": {"period": 20}},
                },
                {
                    "type": "condition",
                    "left": {"type": "indicator", "indicator": "rsi", "params": {"period": 14}},
                    "comparator": ">",
                    "right": {"type": "number", "value": 75},
                },
            ],
        },
        long_only=True,
    )

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert set(signals.unique()).issubset({0.0, 1.0})
    assert (signals == 1.0).any()


def test_rule_blocks_strategy_exposes_indicator_series() -> None:
    prices = _build_prices()
    strategy = RuleBlocksStrategy(
        entry_rule={
            "type": "condition",
            "left": {"type": "indicator", "indicator": "macd_line", "params": {"fast_period": 12, "slow_period": 26, "signal_period": 9}},
            "comparator": ">",
            "right": {"type": "indicator", "indicator": "macd_signal", "params": {"fast_period": 12, "slow_period": 26, "signal_period": 9}},
        },
        exit_rule={
            "type": "condition",
            "left": {"type": "price", "field": "close"},
            "comparator": "<",
            "right": {"type": "indicator", "indicator": "bollinger_lower", "params": {"period": 20, "std_dev_multiplier": 2.0, "ma_type": "sma"}},
        },
    )

    indicators = strategy.indicator_series(prices)
    assert indicators
    assert any("MACD" in name for name in indicators.keys())
    assert any("Bollinger Lower" in name for name in indicators.keys())


def test_rule_blocks_strategy_validates_payload_shape() -> None:
    with pytest.raises(ValueError, match="Rule node type must be either 'condition' or 'group'"):
        RuleBlocksStrategy(
            entry_rule={"type": "unsupported"},
            exit_rule={"type": "condition", "left": {"type": "number", "value": 1}, "comparator": ">", "right": {"type": "number", "value": 0}},
        )


def test_strategy_registry_creates_rule_blocks_strategy() -> None:
    strategy = StrategyRegistry.create(
        "rule_blocks",
        {
            "entry_rule": {
                "type": "condition",
                "left": {"type": "price", "field": "close"},
                "comparator": ">",
                "right": {"type": "indicator", "indicator": "ema", "params": {"period": 20}},
            },
            "exit_rule": {
                "type": "condition",
                "left": {"type": "price", "field": "close"},
                "comparator": "<",
                "right": {"type": "indicator", "indicator": "ema", "params": {"period": 20}},
            },
            "long_only": True,
        },
    )
    assert isinstance(strategy, RuleBlocksStrategy)
