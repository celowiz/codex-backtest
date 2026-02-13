export interface AppSettings {
  defaults: {
    symbol: string;
    benchmarkSymbols: string[];
    lookbackYears: number;
    period: number;
    oversold: number;
    overbought: number;
    longOnly: boolean;
    initialCapital: number;
    commission: number;
    slippage: number;
  };
  history: {
    pageSize: number;
    autoOpenHistoryAfterBacktest: boolean;
  };
}

export const DEFAULT_APP_SETTINGS: AppSettings = {
  defaults: {
    symbol: "AAPL",
    benchmarkSymbols: [],
    lookbackYears: 2,
    period: 14,
    oversold: 30,
    overbought: 70,
    longOnly: true,
    initialCapital: 100000,
    commission: 0.001,
    slippage: 0.0005,
  },
  history: {
    pageSize: 25,
    autoOpenHistoryAfterBacktest: false,
  },
};
