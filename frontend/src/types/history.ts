import type { SeriesPoint, Trade } from "@/types/backtest";

export interface BacktestExecutionInputs {
  strategy_parameters: Record<string, unknown>;
  long_only?: boolean | null;
  commission?: number | null;
  slippage?: number | null;
  initial_capital?: number | null;
  benchmark_symbol?: string | null;
  benchmark_symbols?: string[] | null;
  start_date?: string | null;
  end_date?: string | null;
}

export interface BacktestHistoryItem {
  backtest_id: number;
  symbol: string;
  strategy: string;
  created_at: string;
  metrics: Record<string, number>;
  inputs: BacktestExecutionInputs;
  report_available: boolean;
}

export interface BacktestHistoryDetail extends BacktestHistoryItem {
  equity_curve: SeriesPoint[];
  returns: SeriesPoint[];
  positions: SeriesPoint[];
  trades: Trade[];
}
