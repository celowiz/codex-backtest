"""QuantStats reporting adapter for backtest results."""

from __future__ import annotations

import os
import tempfile
import threading
from pathlib import Path

import pandas as pd

from app.backtesting.models import BacktestResult

_MATPLOTLIB_CONFIGURED = False
_TEARSHEET_LOCK = threading.Lock()


def _configure_matplotlib() -> None:
    """Configure matplotlib for server-side report generation."""
    global _MATPLOTLIB_CONFIGURED
    if _MATPLOTLIB_CONFIGURED:
        return

    config_dir = Path(tempfile.gettempdir()) / "codex-backtest-mplconfig"
    config_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(config_dir))

    import matplotlib

    matplotlib.use("Agg", force=True)
    _MATPLOTLIB_CONFIGURED = True


class QuantStatsReporter:
    """Adapter that converts BacktestResult into QuantStats reports."""

    def generate_tearsheet(self, result: BacktestResult, output_path: str) -> Path:
        """Generate an HTML tear sheet from backtest returns."""
        _configure_matplotlib()
        import quantstats as qs

        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)

        returns = result.returns.copy()
        returns.index = pd.to_datetime(returns.index)

        with _TEARSHEET_LOCK:
            qs.reports.html(returns=returns, output=str(destination), title="Quant Research Agent Backtest Tearsheet")
        return destination

    def to_json_summary(self, result: BacktestResult) -> dict[str, float | int]:
        """Return a compact JSON-serializable summary."""
        total_return = float((1.0 + result.returns.fillna(0.0)).prod() - 1.0) if not result.returns.empty else 0.0
        return {
            "total_return": total_return,
            "trade_count": int(len(result.trades)),
            **{key: float(value) for key, value in result.metrics.items()},
        }
