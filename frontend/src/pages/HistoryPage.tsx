import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";

import { DownloadTearsheetButton } from "@/components/backtest/DownloadTearsheetButton";
import { EquityCurveChartCard } from "@/components/backtest/EquityCurveChartCard";
import { MetricsGrid } from "@/components/backtest/MetricsGrid";
import { TradesTableCard } from "@/components/backtest/TradesTableCard";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getApiErrorMessage, getBacktestHistoryDetail, getStrategyCatalog, listBacktestHistory } from "@/lib/api";
import { formatCurrency, formatDateTime, formatPercent, formatRatio } from "@/lib/format";

interface HistoryPageProps {
  pageSize: number;
  initialBacktestId?: number | null;
}

export function HistoryPage({ pageSize, initialBacktestId = null }: HistoryPageProps) {
  const [symbolFilter, setSymbolFilter] = useState("");
  const [strategyFilter, setStrategyFilter] = useState("");
  const [selectedBacktestId, setSelectedBacktestId] = useState<number | null>(initialBacktestId);

  useEffect(() => {
    if (initialBacktestId !== null) {
      setSelectedBacktestId(initialBacktestId);
    }
  }, [initialBacktestId]);

  const historyQuery = useQuery({
    queryKey: ["backtest-history", pageSize, symbolFilter, strategyFilter],
    queryFn: () =>
      listBacktestHistory({
        limit: pageSize,
        symbol: symbolFilter.trim() || undefined,
        strategy: strategyFilter.trim() || undefined,
      }),
  });

  useEffect(() => {
    if (!historyQuery.data?.length) {
      if (selectedBacktestId !== initialBacktestId) {
        setSelectedBacktestId(null);
      }
      return;
    }
    if (selectedBacktestId === null) {
      setSelectedBacktestId(historyQuery.data[0].backtest_id);
      return;
    }
    const hasCurrent = historyQuery.data.some((item) => item.backtest_id === selectedBacktestId);
    if (!hasCurrent && selectedBacktestId !== initialBacktestId) {
      setSelectedBacktestId(historyQuery.data[0].backtest_id);
    }
  }, [historyQuery.data, selectedBacktestId, initialBacktestId]);

  const detailQuery = useQuery({
    queryKey: ["backtest-history-detail", selectedBacktestId],
    queryFn: () => getBacktestHistoryDetail(Number(selectedBacktestId)),
    enabled: selectedBacktestId !== null,
  });

  const catalogQuery = useQuery({
    queryKey: ["strategy-catalog"],
    queryFn: getStrategyCatalog,
  });

  const strategyOptions = useMemo(() => {
    const set = new Set<string>(catalogQuery.data?.strategies ?? []);
    for (const historyItem of historyQuery.data ?? []) {
      set.add(historyItem.strategy);
    }
    return Array.from(set.values()).sort();
  }, [catalogQuery.data?.strategies, historyQuery.data]);

  return (
    <div className="grid items-start gap-6 xl:grid-cols-[460px_1fr]">
      <Card className="panel-hover">
        <CardHeader>
          <CardTitle>Backtest Runs</CardTitle>
          <CardDescription>Historical runs with timestamp, strategy inputs, and key metrics.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="history-symbol-filter">Symbol</Label>
              <Input
                id="history-symbol-filter"
                value={symbolFilter}
                onChange={(event) => setSymbolFilter(event.target.value.toUpperCase())}
                placeholder="AAPL"
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="history-strategy-filter">Strategy</Label>
              <Select
                id="history-strategy-filter"
                value={strategyFilter}
                onChange={(event) => setStrategyFilter(event.target.value)}
              >
                <option value="">All</option>
                {strategyOptions.map((strategy) => (
                  <option key={strategy} value={strategy}>
                    {strategy.toUpperCase()}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          {historyQuery.isLoading ? (
            <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
              Loading backtest history...
            </div>
          ) : historyQuery.isError ? (
            <Alert>{getApiErrorMessage(historyQuery.error)}</Alert>
          ) : historyQuery.data?.length ? (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Symbol</TableHead>
                  <TableHead>Strategy</TableHead>
                  <TableHead className="text-right">Sharpe</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {historyQuery.data.map((run) => (
                  <TableRow
                    key={run.backtest_id}
                    className="cursor-pointer"
                    data-state={run.backtest_id === selectedBacktestId ? "selected" : undefined}
                    onClick={() => setSelectedBacktestId(run.backtest_id)}
                  >
                    <TableCell className="text-xs">{formatDateTime(run.created_at)}</TableCell>
                    <TableCell>{run.symbol}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{run.strategy.toUpperCase()}</Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono">
                      {formatRatio(run.metrics.sharpe_ratio ?? 0)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          ) : (
            <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
              No backtest found for current filters.
            </div>
          )}
        </CardContent>
      </Card>

      <div className="space-y-6">
        {detailQuery.isLoading ? (
          <Card>
            <CardContent className="py-12 text-center text-sm text-muted-foreground">Loading selected backtest...</CardContent>
          </Card>
        ) : detailQuery.isError ? (
          <Alert>{getApiErrorMessage(detailQuery.error)}</Alert>
        ) : detailQuery.data ? (
          <>
            <Card className="panel-hover">
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div>
                    <CardTitle>
                      {detailQuery.data.symbol} • {detailQuery.data.strategy.toUpperCase()}
                    </CardTitle>
                    <CardDescription>Executed at {formatDateTime(detailQuery.data.created_at)}</CardDescription>
                  </div>
                  <DownloadTearsheetButton backtestId={detailQuery.data.backtest_id} />
                </div>
              </CardHeader>
              <CardContent className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div className="rounded-md border border-border/80 bg-muted/20 p-3">
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Capital</p>
                  <p className="font-mono text-sm">{formatCurrency(detailQuery.data.inputs.initial_capital ?? 0)}</p>
                </div>
                <div className="rounded-md border border-border/80 bg-muted/20 p-3">
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Costs</p>
                  <p className="font-mono text-sm">
                    Comm {formatPercent(detailQuery.data.inputs.commission ?? 0)} / Slip{" "}
                    {formatPercent(detailQuery.data.inputs.slippage ?? 0)}
                  </p>
                </div>
                <div className="rounded-md border border-border/80 bg-muted/20 p-3">
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Date Range</p>
                  <p className="font-mono text-sm">
                    {detailQuery.data.inputs.start_date ?? "..."} to {detailQuery.data.inputs.end_date ?? "..."}
                  </p>
                </div>
                <div className="rounded-md border border-border/80 bg-muted/20 p-3 sm:col-span-2 lg:col-span-3">
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Strategy Parameters</p>
                  <p className="mt-1 font-mono text-sm">
                    {Object.entries(detailQuery.data.inputs.strategy_parameters)
                      .map(([key, value]) => `${key}=${String(value)}`)
                      .join(" | ") || "No strategy parameters"}
                  </p>
                </div>
              </CardContent>
            </Card>

            <EquityCurveChartCard
              equityCurve={detailQuery.data.equity_curve}
              buyAndHold={[]}
              benchmarks={[]}
              isLoading={false}
            />
            <MetricsGrid metrics={detailQuery.data.metrics} isLoading={false} />
            <TradesTableCard trades={detailQuery.data.trades} isLoading={false} />
          </>
        ) : (
          <Card>
            <CardContent className="py-12 text-center text-sm text-muted-foreground">
              Select one backtest run to inspect details.
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}
