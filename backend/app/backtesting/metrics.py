"""Performance metric calculations independent of reporting libraries."""

from __future__ import annotations

import math

import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def _safe_divide(numerator: float, denominator: float) -> float:
    if denominator == 0.0:
        return 0.0
    return numerator / denominator


def _annualization_years(returns: pd.Series) -> float:
    if returns.empty:
        return 0.0
    return max(len(returns) / TRADING_DAYS_PER_YEAR, 1.0 / TRADING_DAYS_PER_YEAR)


def calculate_metrics(
    returns: pd.Series,
    equity_curve: pd.Series,
    drawdown: pd.Series,
    trades: pd.DataFrame,
    benchmark_returns: pd.Series | None = None,
) -> dict[str, float]:
    """Calculate strategy and optional benchmark-relative performance metrics."""
    clean_returns = returns.fillna(0.0).astype(float)
    years = _annualization_years(clean_returns)

    final_equity = float(equity_curve.iloc[-1]) if not equity_curve.empty else 0.0
    initial_equity = float(equity_curve.iloc[0]) if not equity_curve.empty else 0.0
    total_return = _safe_divide(final_equity, initial_equity) - 1.0 if initial_equity > 0.0 else 0.0

    cagr = (1.0 + total_return) ** (1.0 / years) - 1.0 if years > 0.0 and (1.0 + total_return) > 0.0 else 0.0

    volatility = clean_returns.std(ddof=0) * math.sqrt(TRADING_DAYS_PER_YEAR)
    sharpe = _safe_divide(clean_returns.mean() * TRADING_DAYS_PER_YEAR, volatility)

    downside = clean_returns.where(clean_returns < 0.0, 0.0)
    downside_volatility = downside.std(ddof=0) * math.sqrt(TRADING_DAYS_PER_YEAR)
    sortino = _safe_divide(clean_returns.mean() * TRADING_DAYS_PER_YEAR, downside_volatility)

    max_drawdown = float(drawdown.min()) if not drawdown.empty else 0.0
    calmar = _safe_divide(cagr, abs(max_drawdown)) if max_drawdown < 0.0 else 0.0

    if trades.empty:
        win_rate = 0.0
        profit_factor = 0.0
    else:
        winners = trades.loc[trades["net_return"] > 0.0, "net_return"]
        losers = trades.loc[trades["net_return"] < 0.0, "net_return"]
        win_rate = float((trades["net_return"] > 0.0).mean())
        gross_profit = float(winners.sum())
        gross_loss = float(losers.sum())
        profit_factor = _safe_divide(gross_profit, abs(gross_loss)) if gross_loss < 0.0 else 0.0

    metrics: dict[str, float] = {
        "total_return": total_return,
        "cagr": cagr,
        "sharpe_ratio": sharpe,
        "sortino_ratio": sortino,
        "max_drawdown": max_drawdown,
        "volatility": volatility,
        "calmar_ratio": calmar,
        "win_rate": win_rate,
        "profit_factor": profit_factor,
    }

    if benchmark_returns is not None and not benchmark_returns.empty:
        aligned_benchmark = benchmark_returns.reindex(clean_returns.index).fillna(0.0).astype(float)
        benchmark_total_return = (1.0 + aligned_benchmark).prod() - 1.0
        excess_daily = clean_returns - aligned_benchmark

        tracking_error = excess_daily.std(ddof=0) * math.sqrt(TRADING_DAYS_PER_YEAR)
        information_ratio = _safe_divide(excess_daily.mean() * TRADING_DAYS_PER_YEAR, tracking_error)

        benchmark_variance = aligned_benchmark.var(ddof=0)
        covariance = clean_returns.cov(aligned_benchmark, ddof=0)
        beta = _safe_divide(float(covariance), float(benchmark_variance)) if benchmark_variance != 0.0 else 0.0

        alpha = (clean_returns.mean() - (beta * aligned_benchmark.mean())) * TRADING_DAYS_PER_YEAR

        metrics.update(
            {
                "benchmark_total_return": float(benchmark_total_return),
                "excess_return": float(metrics["total_return"] - benchmark_total_return),
                "tracking_error": float(tracking_error),
                "information_ratio": float(information_ratio),
                "beta": float(beta),
                "alpha": float(alpha),
            }
        )

    return metrics
