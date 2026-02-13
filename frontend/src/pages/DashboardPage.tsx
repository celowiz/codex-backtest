import { useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { BarChartBig } from "lucide-react";

import { BacktestConfigurationCard } from "@/components/backtest/BacktestConfigurationCard";
import { DownloadTearsheetButton } from "@/components/backtest/DownloadTearsheetButton";
import { EquityCurveChartCard } from "@/components/backtest/EquityCurveChartCard";
import { MetricsGrid } from "@/components/backtest/MetricsGrid";
import { StrategyDiagnosticsChartCard } from "@/components/backtest/StrategyDiagnosticsChartCard";
import { TradesTableCard } from "@/components/backtest/TradesTableCard";
import { getApiErrorMessage, runBacktest } from "@/lib/api";
import type { BacktestRequest, BacktestResponse } from "@/types/backtest";
import type { StrategyTemplate } from "@/types/strategy";

interface DashboardPageProps {
  defaults?: {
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
  selectedTemplate?: StrategyTemplate | null;
  onBacktestCompleted?: (response: BacktestResponse) => void;
}

export function DashboardPage({ defaults, selectedTemplate, onBacktestCompleted }: DashboardPageProps) {
  const [result, setResult] = useState<BacktestResponse | null>(null);

  const runBacktestMutation = useMutation({
    mutationFn: (payload: BacktestRequest) => runBacktest(payload),
    onSuccess: (response) => {
      setResult(response);
      onBacktestCompleted?.(response);
    },
  });

  const metrics = useMemo(() => result?.metrics ?? {}, [result]);
  const equityCurve = useMemo(() => result?.equity_curve ?? [], [result]);
  const buyAndHold = useMemo(() => result?.buy_and_hold ?? [], [result]);
  const benchmarks = useMemo(() => result?.benchmarks ?? [], [result]);
  const candles = useMemo(() => result?.candles ?? [], [result]);
  const indicator = useMemo(() => result?.indicator ?? null, [result]);
  const indicators = useMemo(() => result?.indicators ?? [], [result]);
  const signals = useMemo(() => result?.signals ?? [], [result]);
  const shares = useMemo(() => result?.shares ?? [], [result]);
  const trades = useMemo(() => result?.trades ?? [], [result]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-muted-foreground">Execution and Analytics</p>
          <h3 className="mt-2 flex items-center gap-2 text-2xl font-semibold">
            <BarChartBig className="h-6 w-6 text-primary" />
            Quantitative Research Dashboard
          </h3>
        </div>
        <DownloadTearsheetButton backtestId={result?.backtest_id ?? null} />
      </div>

      <section className="grid grid-cols-12 gap-6">
        <div className="col-span-12 xl:col-span-4">
          <BacktestConfigurationCard
            onSubmit={(payload) => runBacktestMutation.mutate(payload)}
            isSubmitting={runBacktestMutation.isPending}
            errorMessage={runBacktestMutation.isError ? getApiErrorMessage(runBacktestMutation.error) : undefined}
            defaults={
              defaults
                ? {
                    symbol: defaults.symbol,
                    benchmarkSymbols: defaults.benchmarkSymbols,
                    lookbackYears: defaults.lookbackYears,
                    period: defaults.period,
                    oversold: defaults.oversold,
                    overbought: defaults.overbought,
                    longOnly: defaults.longOnly,
                    initialCapital: defaults.initialCapital,
                    commission: defaults.commission,
                    slippage: defaults.slippage,
                  }
                : undefined
            }
            selectedTemplate={selectedTemplate}
          />
        </div>
          <div className="col-span-12 xl:col-span-8">
            <EquityCurveChartCard
              equityCurve={equityCurve}
              buyAndHold={buyAndHold}
              benchmarks={benchmarks}
              isLoading={runBacktestMutation.isPending}
            />
          </div>
        <div className="col-span-12">
          <StrategyDiagnosticsChartCard
            candles={candles}
            indicator={indicator}
            indicators={indicators}
            equityCurve={equityCurve}
            signals={signals}
            shares={shares}
            isLoading={runBacktestMutation.isPending}
          />
        </div>
        <div className="col-span-12">
          <MetricsGrid metrics={metrics} isLoading={runBacktestMutation.isPending} />
        </div>
        <div className="col-span-12">
          <TradesTableCard trades={trades} isLoading={runBacktestMutation.isPending} />
        </div>
      </section>
    </div>
  );
}
