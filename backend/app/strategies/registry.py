"""Strategy registry for pluggable strategy instantiation."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from app.strategies.base import Strategy
from app.strategies.bollinger_bands_strategy import BollingerBandsStrategy
from app.strategies.didi_needle_strategy import DidiNeedleStrategy
from app.strategies.macd_strategy import MACDStrategy
from app.strategies.ma_crossover_strategy import MovingAverageCrossoverStrategy
from app.strategies.price_vs_ma_strategy import PriceVsMAStrategy
from app.strategies.rule_blocks_strategy import RuleBlocksStrategy
from app.strategies.rsi_strategy import RSIStrategy


@dataclass(frozen=True, slots=True)
class StrategyParameterOption:
    """One selectable option for strategy parameters."""

    value: str
    label: str


@dataclass(frozen=True, slots=True)
class StrategyParameterDefinition:
    """Serializable parameter definition for strategy catalog responses."""

    key: str
    label: str
    type: str
    required: bool
    default: int | float | str | bool
    min: int | float | None = None
    max: int | float | None = None
    step: int | float | None = None
    options: list[StrategyParameterOption] | None = None


@dataclass(frozen=True, slots=True)
class StrategyCatalogDefinition:
    """Serializable strategy metadata for UI strategy builders."""

    key: str
    label: str
    description: str
    parameters: list[StrategyParameterDefinition]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class StrategyRegistry:
    """Central registry for strategy plug-ins."""

    _strategies: dict[str, type[Strategy]] = {}
    _catalog: dict[str, StrategyCatalogDefinition] = {}

    @classmethod
    def register(
        cls,
        name: str,
        strategy_class: type[Strategy],
        *,
        catalog: StrategyCatalogDefinition | None = None,
    ) -> None:
        normalized_name = name.strip().lower()
        if not normalized_name:
            raise ValueError("Strategy name cannot be empty.")
        if not issubclass(strategy_class, Strategy):
            raise ValueError("strategy_class must inherit from Strategy.")
        cls._strategies[normalized_name] = strategy_class
        if catalog is not None:
            cls._catalog[normalized_name] = catalog

    @classmethod
    def create(cls, name: str, parameters: dict[str, Any] | None = None) -> Strategy:
        normalized_name = name.strip().lower()
        strategy_class = cls._strategies.get(normalized_name)
        if strategy_class is None:
            available = ", ".join(sorted(cls._strategies.keys()))
            raise ValueError(f"Strategy '{name}' is not registered. Available strategies: {available}")

        kwargs = dict(parameters or {})
        try:
            return strategy_class(**kwargs)
        except TypeError as exc:
            raise ValueError(f"Invalid parameters for strategy '{normalized_name}': {exc}") from exc
        except ValueError as exc:
            raise ValueError(f"Invalid configuration for strategy '{normalized_name}': {exc}") from exc

    @classmethod
    def available(cls) -> list[str]:
        """Return sorted list of registered strategy names."""
        return sorted(cls._strategies.keys())

    @classmethod
    def catalog(cls) -> list[dict[str, Any]]:
        """Return strategy metadata for all registered catalog entries."""
        ordered_keys = cls.available()
        return [cls._catalog[key].to_dict() for key in ordered_keys if key in cls._catalog]


MA_TYPE_OPTIONS = [
    StrategyParameterOption(value="sma", label="Simple Moving Average (SMA)"),
    StrategyParameterOption(value="ema", label="Exponential Moving Average (EMA)"),
    StrategyParameterOption(value="weighted_ewma", label="Weighted EWMA (WMA)"),
]

StrategyRegistry.register("rule_blocks", RuleBlocksStrategy)

StrategyRegistry.register(
    "didi_needle",
    DidiNeedleStrategy,
    catalog=StrategyCatalogDefinition(
        key="didi_needle",
        label="Didi Needle",
        description="Normalizes short and long moving averages by a base moving average and trades their crossover.",
        parameters=[
            StrategyParameterDefinition(
                key="short_period",
                label="Short MA Period",
                type="int",
                required=True,
                min=2,
                max=120,
                step=1,
                default=3,
            ),
            StrategyParameterDefinition(
                key="base_period",
                label="Base MA Period",
                type="int",
                required=True,
                min=3,
                max=200,
                step=1,
                default=8,
            ),
            StrategyParameterDefinition(
                key="long_period",
                label="Long MA Period",
                type="int",
                required=True,
                min=4,
                max=400,
                step=1,
                default=20,
            ),
            StrategyParameterDefinition(
                key="ma_type",
                label="MA Type",
                type="select",
                required=True,
                default="sma",
                options=MA_TYPE_OPTIONS,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

StrategyRegistry.register(
    "macd",
    MACDStrategy,
    catalog=StrategyCatalogDefinition(
        key="macd",
        label="MACD Crossover",
        description="Generates trend-following entries from MACD line and signal line crossovers.",
        parameters=[
            StrategyParameterDefinition(
                key="fast_period",
                label="Fast EMA Period",
                type="int",
                required=True,
                min=2,
                max=100,
                step=1,
                default=12,
            ),
            StrategyParameterDefinition(
                key="slow_period",
                label="Slow EMA Period",
                type="int",
                required=True,
                min=3,
                max=200,
                step=1,
                default=26,
            ),
            StrategyParameterDefinition(
                key="signal_period",
                label="Signal EMA Period",
                type="int",
                required=True,
                min=2,
                max=100,
                step=1,
                default=9,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

StrategyRegistry.register(
    "bollinger_bands",
    BollingerBandsStrategy,
    catalog=StrategyCatalogDefinition(
        key="bollinger_bands",
        label="Bollinger Bands Mean Reversion",
        description="Buys near lower band extremes and exits or shorts near upper band extremes.",
        parameters=[
            StrategyParameterDefinition(
                key="period",
                label="Band Period",
                type="int",
                required=True,
                min=2,
                max=300,
                step=1,
                default=20,
            ),
            StrategyParameterDefinition(
                key="std_dev_multiplier",
                label="Std Dev Multiplier",
                type="float",
                required=True,
                min=0.1,
                max=5.0,
                step=0.1,
                default=2.0,
            ),
            StrategyParameterDefinition(
                key="ma_type",
                label="Midline MA Type",
                type="select",
                required=True,
                default="sma",
                options=MA_TYPE_OPTIONS,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

StrategyRegistry.register(
    "rsi",
    RSIStrategy,
    catalog=StrategyCatalogDefinition(
        key="rsi",
        label="RSI Mean Reversion",
        description="Generates entries from RSI oversold/overbought zones.",
        parameters=[
            StrategyParameterDefinition(
                key="period",
                label="RSI Period",
                type="int",
                required=True,
                min=2,
                max=200,
                step=1,
                default=14,
            ),
            StrategyParameterDefinition(
                key="oversold",
                label="Oversold",
                type="float",
                required=True,
                min=1,
                max=99,
                step=1,
                default=30,
            ),
            StrategyParameterDefinition(
                key="overbought",
                label="Overbought",
                type="float",
                required=True,
                min=1,
                max=99,
                step=1,
                default=70,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

StrategyRegistry.register(
    "price_vs_ma",
    PriceVsMAStrategy,
    catalog=StrategyCatalogDefinition(
        key="price_vs_ma",
        label="Price vs Moving Average",
        description="Signals long or short depending on whether price is above or below a moving average.",
        parameters=[
            StrategyParameterDefinition(
                key="period",
                label="MA Period",
                type="int",
                required=True,
                min=2,
                max=300,
                step=1,
                default=20,
            ),
            StrategyParameterDefinition(
                key="ma_type",
                label="MA Type",
                type="select",
                required=True,
                default="sma",
                options=MA_TYPE_OPTIONS,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

StrategyRegistry.register(
    "ma_crossover",
    MovingAverageCrossoverStrategy,
    catalog=StrategyCatalogDefinition(
        key="ma_crossover",
        label="Moving Average Crossover",
        description="Uses fast and slow moving-average relationship as trend signal.",
        parameters=[
            StrategyParameterDefinition(
                key="fast_period",
                label="Fast MA Period",
                type="int",
                required=True,
                min=2,
                max=200,
                step=1,
                default=10,
            ),
            StrategyParameterDefinition(
                key="slow_period",
                label="Slow MA Period",
                type="int",
                required=True,
                min=3,
                max=400,
                step=1,
                default=30,
            ),
            StrategyParameterDefinition(
                key="ma_type",
                label="MA Type",
                type="select",
                required=True,
                default="sma",
                options=MA_TYPE_OPTIONS,
            ),
            StrategyParameterDefinition(
                key="long_only",
                label="Long Only",
                type="boolean",
                required=False,
                default=True,
            ),
        ],
    ),
)

# TODO: Add multi-timeframe support for strategy signal contexts.
# TODO: Add feature engineering pipeline integration for non-price inputs.
# TODO: Add ML-based strategies with model artifact and inference lifecycle hooks.
# TODO: Add strategy composition primitives (ensembles, voting, conditional routing).
# TODO: Add risk management overlay integration for exposure and stop controls.
# TODO: Add walk-forward validation orchestration at strategy execution boundaries.
# TODO: Add portfolio-level strategies spanning multi-asset universes.
