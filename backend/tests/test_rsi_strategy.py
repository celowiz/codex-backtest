"""Unit tests for RSI strategy plug-in."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.strategies.bollinger_bands_strategy import BollingerBandsStrategy
from app.strategies.didi_needle_strategy import DidiNeedleStrategy
from app.strategies.macd_strategy import MACDStrategy
from app.strategies.ma_crossover_strategy import MovingAverageCrossoverStrategy
from app.strategies.price_vs_ma_strategy import PriceVsMAStrategy
from app.strategies.registry import StrategyRegistry
from app.strategies.rsi_strategy import RSIStrategy


def _build_prices() -> pd.Series:
    dates = pd.date_range("2023-01-02", periods=260, freq="B")
    trend = np.linspace(0.0, 8.0, len(dates))
    wave = 7.5 * np.sin(np.linspace(0.0, 30.0, len(dates)))
    prices = 100.0 + trend + wave
    return pd.Series(prices, index=dates, dtype=float)


def test_rsi_strategy_long_only_generates_only_long_and_flat_signals() -> None:
    prices = _build_prices()
    strategy = RSIStrategy(period=14, oversold=35.0, overbought=65.0, long_only=True)

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert not signals.empty
    assert set(signals.unique()).issubset({0.0, 1.0})
    assert (signals == 1.0).any()


def test_rsi_strategy_long_short_can_generate_short_signals() -> None:
    prices = _build_prices()
    strategy = RSIStrategy(period=14, oversold=35.0, overbought=65.0, long_only=False)

    signals = strategy.generate_signals(prices)

    assert set(signals.unique()).issubset({-1.0, 0.0, 1.0})
    assert (signals == -1.0).any()


def test_strategy_registry_creates_pre_registered_rsi() -> None:
    strategy = StrategyRegistry.create("rsi", {"period": 14, "oversold": 30, "overbought": 70, "long_only": True})
    assert isinstance(strategy, RSIStrategy)


def test_strategy_registry_raises_for_unknown_strategy() -> None:
    with pytest.raises(ValueError, match="not registered"):
        StrategyRegistry.create("unknown_strategy", {})


def test_price_vs_ma_strategy_supports_ma_types_and_short_signals() -> None:
    prices = _build_prices()
    strategy = PriceVsMAStrategy(period=20, ma_type="weighted_ewma", long_only=False)

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert set(signals.unique()).issubset({-1.0, 0.0, 1.0})
    assert (signals == 1.0).any()
    assert (signals == -1.0).any()


def test_ma_crossover_strategy_validates_period_relationship() -> None:
    with pytest.raises(ValueError, match="fast_period must be lower than slow_period"):
        MovingAverageCrossoverStrategy(fast_period=30, slow_period=20, ma_type="sma", long_only=True)


def test_strategy_registry_creates_ma_strategies() -> None:
    by_price = StrategyRegistry.create("price_vs_ma", {"period": 20, "ma_type": "ema", "long_only": True})
    crossover = StrategyRegistry.create(
        "ma_crossover",
        {"fast_period": 10, "slow_period": 30, "ma_type": "weighted_ewma", "long_only": False},
    )

    assert isinstance(by_price, PriceVsMAStrategy)
    assert isinstance(crossover, MovingAverageCrossoverStrategy)


def test_didi_needle_strategy_supports_long_short_signals() -> None:
    prices = _build_prices()
    strategy = DidiNeedleStrategy(short_period=3, base_period=8, long_period=20, ma_type="sma", long_only=False)

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert set(signals.unique()).issubset({-1.0, 0.0, 1.0})
    assert (signals == 1.0).any()
    assert (signals == -1.0).any()


def test_didi_needle_strategy_validates_period_ordering() -> None:
    with pytest.raises(ValueError, match="short_period < base_period < long_period"):
        DidiNeedleStrategy(short_period=8, base_period=8, long_period=20)


def test_macd_strategy_supports_long_short_signals() -> None:
    prices = _build_prices()
    strategy = MACDStrategy(fast_period=12, slow_period=26, signal_period=9, long_only=False)

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert set(signals.unique()).issubset({-1.0, 0.0, 1.0})
    assert (signals == 1.0).any()
    assert (signals == -1.0).any()


def test_macd_strategy_validates_period_relationship() -> None:
    with pytest.raises(ValueError, match="fast_period must be lower than slow_period"):
        MACDStrategy(fast_period=26, slow_period=12, signal_period=9)


def test_bollinger_bands_strategy_supports_ma_type_and_short_signals() -> None:
    prices = _build_prices()
    strategy = BollingerBandsStrategy(period=20, std_dev_multiplier=1.2, ma_type="ema", long_only=False)

    signals = strategy.generate_signals(prices)

    assert signals.index.equals(prices.index)
    assert set(signals.unique()).issubset({-1.0, 0.0, 1.0})
    assert (signals != 0.0).any()

    indicator_placements = strategy.indicator_placements()
    assert indicator_placements
    assert all(placement == "overlay_price" for placement in indicator_placements.values())


def test_strategy_registry_creates_additional_traditional_strategies() -> None:
    didi = StrategyRegistry.create(
        "didi_needle",
        {"short_period": 3, "base_period": 8, "long_period": 20, "ma_type": "sma", "long_only": True},
    )
    macd = StrategyRegistry.create(
        "macd",
        {"fast_period": 12, "slow_period": 26, "signal_period": 9, "long_only": False},
    )
    bollinger = StrategyRegistry.create(
        "bollinger_bands",
        {"period": 20, "std_dev_multiplier": 2.0, "ma_type": "sma", "long_only": True},
    )

    assert isinstance(didi, DidiNeedleStrategy)
    assert isinstance(macd, MACDStrategy)
    assert isinstance(bollinger, BollingerBandsStrategy)
