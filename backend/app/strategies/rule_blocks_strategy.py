"""Composable block-based strategy using nested logical conditions."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd

from app.strategies.base import Strategy
from app.strategies.moving_average_utils import compute_moving_average, normalize_ma_type

Comparator = Literal[">", ">=", "<", "<=", "==", "!="]
RuleOperator = Literal["AND", "OR"]

_MAX_RULE_DEPTH = 8
_MAX_RULE_NODES = 128


@dataclass(frozen=True, slots=True)
class OperandSpec:
    """One side of a rule condition."""

    type: Literal["price", "indicator", "number"]
    field: str | None = None
    indicator: str | None = None
    params: dict[str, Any] | None = None
    value: float | None = None


@dataclass(frozen=True, slots=True)
class ConditionNode:
    """Leaf condition comparing two operands."""

    left: OperandSpec
    comparator: Comparator
    right: OperandSpec


@dataclass(frozen=True, slots=True)
class GroupNode:
    """Nested logical group for composing conditions."""

    operator: RuleOperator
    children: list[ConditionNode | "GroupNode"]


def _validate_int_parameter(params: dict[str, Any], key: str, *, minimum: int = 2) -> int:
    value = params.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"Indicator parameter '{key}' must be an integer.")
    if value < minimum:
        raise ValueError(f"Indicator parameter '{key}' must be >= {minimum}.")
    return value


def _validate_float_parameter(params: dict[str, Any], key: str, *, minimum: float = 0.0) -> float:
    value = params.get(key)
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"Indicator parameter '{key}' must be a number.")
    numeric = float(value)
    if numeric < minimum:
        raise ValueError(f"Indicator parameter '{key}' must be >= {minimum}.")
    return numeric


def _normalize_indicator_spec(indicator: str, params: dict[str, Any] | None) -> dict[str, Any]:
    normalized_indicator = indicator.strip().lower()
    normalized_params = dict(params or {})

    if normalized_indicator == "rsi":
        period = _validate_int_parameter(normalized_params, "period", minimum=2)
        return {"indicator": "rsi", "params": {"period": period}}

    if normalized_indicator in {"sma", "ema", "weighted_ewma"}:
        period = _validate_int_parameter(normalized_params, "period", minimum=2)
        return {"indicator": normalized_indicator, "params": {"period": period}}

    if normalized_indicator in {"macd_line", "macd_signal", "macd_hist"}:
        fast_period = _validate_int_parameter(normalized_params, "fast_period", minimum=2)
        slow_period = _validate_int_parameter(normalized_params, "slow_period", minimum=3)
        signal_period = _validate_int_parameter(normalized_params, "signal_period", minimum=2)
        if fast_period >= slow_period:
            raise ValueError("MACD parameters must satisfy fast_period < slow_period.")
        return {
            "indicator": normalized_indicator,
            "params": {
                "fast_period": fast_period,
                "slow_period": slow_period,
                "signal_period": signal_period,
            },
        }

    if normalized_indicator in {"bollinger_upper", "bollinger_lower"}:
        period = _validate_int_parameter(normalized_params, "period", minimum=2)
        std_dev_multiplier = _validate_float_parameter(normalized_params, "std_dev_multiplier", minimum=0.01)
        ma_type = normalize_ma_type(str(normalized_params.get("ma_type", "sma")))
        return {
            "indicator": normalized_indicator,
            "params": {
                "period": period,
                "std_dev_multiplier": std_dev_multiplier,
                "ma_type": ma_type,
            },
        }

    raise ValueError(
        f"Unsupported indicator '{indicator}'. "
        "Supported: rsi, sma, ema, weighted_ewma, macd_line, macd_signal, macd_hist, bollinger_upper, bollinger_lower."
    )


def _operand_signature(operand: OperandSpec) -> str:
    if operand.type == "price":
        return "price:close"
    if operand.type == "number":
        return f"number:{operand.value}"
    assert operand.indicator is not None
    payload = {"indicator": operand.indicator, "params": operand.params or {}}
    return f"indicator:{json.dumps(payload, sort_keys=True)}"


def _indicator_display_name(indicator: str, params: dict[str, Any]) -> str:
    if indicator == "rsi":
        return f"RSI ({params['period']})"
    if indicator == "sma":
        return f"SMA ({params['period']})"
    if indicator == "ema":
        return f"EMA ({params['period']})"
    if indicator == "weighted_ewma":
        return f"Weighted EWMA ({params['period']})"
    if indicator in {"macd_line", "macd_signal", "macd_hist"}:
        base = f"MACD ({params['fast_period']},{params['slow_period']},{params['signal_period']})"
        if indicator == "macd_line":
            return f"{base} Line"
        if indicator == "macd_signal":
            return f"{base} Signal"
        return f"{base} Hist"
    if indicator in {"bollinger_upper", "bollinger_lower"}:
        side = "Upper" if indicator.endswith("upper") else "Lower"
        return f"Bollinger {side} ({params['period']}, {params['std_dev_multiplier']:g}x)"
    return indicator


def _indicator_placement(indicator: str) -> Literal["overlay_price", "separate"]:
    if indicator in {"sma", "ema", "weighted_ewma", "bollinger_upper", "bollinger_lower"}:
        return "overlay_price"
    return "separate"


class RuleBlocksStrategy(Strategy):
    """Evaluate user-defined rule trees and translate them into trading signals."""

    def __init__(
        self,
        entry_rule: dict[str, Any],
        exit_rule: dict[str, Any],
        long_only: bool = True,
    ) -> None:
        if not isinstance(long_only, bool):
            raise ValueError("long_only must be a boolean value.")
        self._long_only = long_only

        self._node_count = 0
        self._entry_rule = self._parse_rule_node(entry_rule, depth=0)
        self._exit_rule = self._parse_rule_node(exit_rule, depth=0)
        self._indicator_specs = self._collect_indicator_specs(self._entry_rule) | self._collect_indicator_specs(
            self._exit_rule
        )

    def _parse_rule_node(self, node: dict[str, Any], *, depth: int) -> ConditionNode | GroupNode:
        if not isinstance(node, dict):
            raise ValueError("Rule node must be an object.")
        if depth > _MAX_RULE_DEPTH:
            raise ValueError(f"Rule tree depth cannot exceed {_MAX_RULE_DEPTH}.")

        self._node_count += 1
        if self._node_count > _MAX_RULE_NODES:
            raise ValueError(f"Rule tree cannot exceed {_MAX_RULE_NODES} nodes.")

        node_type = str(node.get("type", "")).strip().lower()

        if node_type == "condition":
            left = self._parse_operand(node.get("left"))
            comparator = str(node.get("comparator", "")).strip()
            right = self._parse_operand(node.get("right"))
            if comparator not in {">", ">=", "<", "<=", "==", "!="}:
                raise ValueError(f"Unsupported comparator '{comparator}'.")
            return ConditionNode(left=left, comparator=comparator, right=right)  # type: ignore[arg-type]

        if node_type == "group":
            operator = str(node.get("operator", "")).strip().upper()
            if operator not in {"AND", "OR"}:
                raise ValueError(f"Unsupported group operator '{operator}'.")

            children_payload = node.get("children")
            if not isinstance(children_payload, list) or len(children_payload) == 0:
                raise ValueError("Group node must contain at least one child.")

            children = [self._parse_rule_node(child, depth=depth + 1) for child in children_payload]
            return GroupNode(operator=operator, children=children)  # type: ignore[arg-type]

        raise ValueError("Rule node type must be either 'condition' or 'group'.")

    def _parse_operand(self, operand: Any) -> OperandSpec:
        if not isinstance(operand, dict):
            raise ValueError("Condition operand must be an object.")

        operand_type = str(operand.get("type", "")).strip().lower()
        if operand_type == "price":
            field = str(operand.get("field", "close")).strip().lower()
            if field != "close":
                raise ValueError(f"Unsupported price field '{field}'. Only 'close' is supported.")
            return OperandSpec(type="price", field="close")

        if operand_type == "number":
            value = operand.get("value")
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise ValueError("Numeric operand must contain a numeric 'value'.")
            numeric = float(value)
            if not math.isfinite(numeric):
                raise ValueError("Numeric operand must be finite.")
            return OperandSpec(type="number", value=numeric)

        if operand_type == "indicator":
            raw_indicator = str(operand.get("indicator", "")).strip().lower()
            raw_params = operand.get("params")
            if raw_params is not None and not isinstance(raw_params, dict):
                raise ValueError("Indicator operand 'params' must be an object.")
            normalized = _normalize_indicator_spec(raw_indicator, raw_params)
            return OperandSpec(
                type="indicator",
                indicator=normalized["indicator"],
                params=normalized["params"],
            )

        raise ValueError(f"Unsupported operand type '{operand_type}'.")

    def _collect_indicator_specs(self, node: ConditionNode | GroupNode) -> set[str]:
        if isinstance(node, GroupNode):
            aggregated: set[str] = set()
            for child in node.children:
                aggregated.update(self._collect_indicator_specs(child))
            return aggregated

        indicators: set[str] = set()
        if node.left.type == "indicator":
            indicators.add(_operand_signature(node.left))
        if node.right.type == "indicator":
            indicators.add(_operand_signature(node.right))
        return indicators

    def _compute_indicator(
        self,
        indicator: str,
        params: dict[str, Any],
        prices: pd.Series,
    ) -> pd.Series:
        if indicator == "rsi":
            period = int(params["period"])
            delta = prices.diff()
            gains = delta.clip(lower=0.0)
            losses = -delta.clip(upper=0.0)
            alpha = 1.0 / float(period)
            avg_gain = gains.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
            avg_loss = losses.ewm(alpha=alpha, min_periods=period, adjust=False).mean()
            rs = avg_gain.div(avg_loss.replace(0.0, np.nan))
            rsi = 100.0 - (100.0 / (1.0 + rs))
            return rsi.replace([np.inf, -np.inf], np.nan)

        if indicator in {"sma", "ema", "weighted_ewma"}:
            return compute_moving_average(prices=prices, period=int(params["period"]), ma_type=indicator)

        if indicator in {"macd_line", "macd_signal", "macd_hist"}:
            fast_period = int(params["fast_period"])
            slow_period = int(params["slow_period"])
            signal_period = int(params["signal_period"])
            ema_fast = prices.ewm(span=fast_period, min_periods=fast_period, adjust=False).mean()
            ema_slow = prices.ewm(span=slow_period, min_periods=slow_period, adjust=False).mean()
            macd_line = ema_fast - ema_slow
            signal_line = macd_line.ewm(span=signal_period, min_periods=signal_period, adjust=False).mean()
            if indicator == "macd_line":
                return macd_line
            if indicator == "macd_signal":
                return signal_line
            return macd_line - signal_line

        if indicator in {"bollinger_upper", "bollinger_lower"}:
            period = int(params["period"])
            std_dev_multiplier = float(params["std_dev_multiplier"])
            ma_type = str(params["ma_type"])
            middle = compute_moving_average(prices=prices, period=period, ma_type=ma_type)
            volatility = prices.rolling(window=period, min_periods=period).std(ddof=0)
            if indicator == "bollinger_upper":
                return middle + (volatility * std_dev_multiplier)
            return middle - (volatility * std_dev_multiplier)

        raise ValueError(f"Unsupported indicator '{indicator}'.")

    def _resolve_operand(
        self,
        operand: OperandSpec,
        prices: pd.Series,
        cache: dict[str, pd.Series],
    ) -> pd.Series:
        if operand.type == "price":
            return prices
        if operand.type == "number":
            value = float(operand.value if operand.value is not None else 0.0)
            return pd.Series(value, index=prices.index, dtype=float)

        assert operand.indicator is not None
        assert operand.params is not None
        signature = _operand_signature(operand)
        cached = cache.get(signature)
        if cached is not None:
            return cached

        computed = self._compute_indicator(operand.indicator, operand.params, prices)
        cache[signature] = computed.astype(float)
        return cache[signature]

    def _evaluate_condition(
        self,
        node: ConditionNode,
        prices: pd.Series,
        cache: dict[str, pd.Series],
    ) -> pd.Series:
        left = self._resolve_operand(node.left, prices, cache)
        right = self._resolve_operand(node.right, prices, cache)

        if node.comparator == ">":
            result = left > right
        elif node.comparator == ">=":
            result = left >= right
        elif node.comparator == "<":
            result = left < right
        elif node.comparator == "<=":
            result = left <= right
        elif node.comparator == "==":
            result = left == right
        else:
            result = left != right

        return result.fillna(False).astype(bool)

    def _evaluate_rule_node(
        self,
        node: ConditionNode | GroupNode,
        prices: pd.Series,
        cache: dict[str, pd.Series],
    ) -> pd.Series:
        if isinstance(node, ConditionNode):
            return self._evaluate_condition(node, prices, cache)

        child_results = [self._evaluate_rule_node(child, prices, cache) for child in node.children]
        if node.operator == "AND":
            combined = child_results[0]
            for item in child_results[1:]:
                combined = combined & item
            return combined

        combined = child_results[0]
        for item in child_results[1:]:
            combined = combined | item
        return combined

    def indicator_series(self, prices: pd.Series) -> dict[str, pd.Series]:
        if prices.empty:
            return {}

        clean_prices = prices.astype(float)
        cache: dict[str, pd.Series] = {}
        output: dict[str, pd.Series] = {}
        for signature in sorted(self._indicator_specs):
            if not signature.startswith("indicator:"):
                continue
            payload = json.loads(signature.removeprefix("indicator:"))
            indicator_name = str(payload["indicator"])
            params = dict(payload["params"])
            operand = OperandSpec(type="indicator", indicator=indicator_name, params=params)
            series = self._resolve_operand(operand, clean_prices, cache)
            label = _indicator_display_name(indicator_name, params)
            output[label] = series
        return output

    def indicator_levels(self) -> dict[str, float]:
        return {"zero": 0.0}

    def indicator_placements(self) -> dict[str, str]:
        placements: dict[str, str] = {}
        for signature in sorted(self._indicator_specs):
            if not signature.startswith("indicator:"):
                continue
            payload = json.loads(signature.removeprefix("indicator:"))
            indicator_name = str(payload["indicator"])
            params = dict(payload["params"])
            label = _indicator_display_name(indicator_name, params)
            placements[label] = _indicator_placement(indicator_name)
        return placements

    def generate_signals(self, prices: pd.Series) -> pd.Series:
        if prices.empty:
            return pd.Series(dtype=float, index=prices.index)

        clean_prices = prices.astype(float)
        cache: dict[str, pd.Series] = {}
        entry_condition = self._evaluate_rule_node(self._entry_rule, clean_prices, cache)
        exit_condition = self._evaluate_rule_node(self._exit_rule, clean_prices, cache)

        signal_events = pd.Series(np.nan, index=clean_prices.index, dtype=float)
        signal_events = signal_events.mask(entry_condition, 1.0)
        if self._long_only:
            signal_events = signal_events.mask(exit_condition, 0.0)
        else:
            signal_events = signal_events.mask(exit_condition, -1.0)

        signals = signal_events.ffill().fillna(0.0)
        return signals.astype(float)
