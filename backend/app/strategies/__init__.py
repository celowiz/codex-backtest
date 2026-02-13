"""Strategy plug-in exports."""

from app.strategies.bollinger_bands_strategy import BollingerBandsStrategy
from app.strategies.base import Strategy
from app.strategies.didi_needle_strategy import DidiNeedleStrategy
from app.strategies.macd_strategy import MACDStrategy
from app.strategies.ma_crossover_strategy import MovingAverageCrossoverStrategy
from app.strategies.price_vs_ma_strategy import PriceVsMAStrategy
from app.strategies.registry import StrategyRegistry
from app.strategies.rule_blocks_strategy import RuleBlocksStrategy
from app.strategies.rsi_strategy import RSIStrategy

__all__ = [
    "BollingerBandsStrategy",
    "DidiNeedleStrategy",
    "MACDStrategy",
    "MovingAverageCrossoverStrategy",
    "PriceVsMAStrategy",
    "RuleBlocksStrategy",
    "RSIStrategy",
    "Strategy",
    "StrategyRegistry",
]
