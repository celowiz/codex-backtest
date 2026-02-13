import type { StrategyType } from "@/types/strategy";

export type MetricKey =
  | "cagr"
  | "sharpe_ratio"
  | "sortino_ratio"
  | "max_drawdown"
  | "volatility"
  | "win_rate"
  | "profit_factor";

export interface SeriesPoint {
  date: string;
  value: number;
}

export interface IndicatorSeriesPoint {
  date: string;
  value: number | null;
}

export interface CandlePoint {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IndicatorSeries {
  name: string;
  series: IndicatorSeriesPoint[];
  levels: Record<string, number>;
  placement?: "overlay_price" | "separate";
}

export interface BenchmarkSeries {
  symbol: string;
  equity_curve: SeriesPoint[];
}

export interface Metric {
  key: MetricKey;
  label: string;
  value: number;
  format: "percent" | "ratio";
}

export interface Trade {
  entry_date: string;
  exit_date: string;
  net_return?: number;
  gross_return?: number;
  return?: number;
  duration: number;
  position_type: string;
}

export interface BacktestResponse {
  backtest_id: number;
  metrics: Record<string, number>;
  candles: CandlePoint[];
  equity_curve: SeriesPoint[];
  buy_and_hold: SeriesPoint[];
  benchmarks: BenchmarkSeries[];
  returns: SeriesPoint[];
  positions: SeriesPoint[];
  signals: SeriesPoint[];
  shares: SeriesPoint[];
  indicators?: IndicatorSeries[];
  indicator: IndicatorSeries | null;
  trades?: Trade[];
}

export interface BacktestRequest {
  symbol: string;
  strategy: StrategyType;
  parameters: Record<string, unknown>;
  long_only?: boolean;
  commission: number;
  slippage: number;
  initial_capital: number;
  benchmark_symbol?: string;
  benchmark_symbols?: string[];
  start_date: string;
  end_date: string;
}
