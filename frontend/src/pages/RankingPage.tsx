import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getApiErrorMessage, listBacktestHistory } from "@/lib/api";
import { formatPercent, formatRatio } from "@/lib/format";
import type { BacktestHistoryItem } from "@/types/history";

const MAX_RANKING_ITEMS = 10;
const HISTORY_PAGE_SIZE = 500;

type RankingEntry = {
  backtestId: number;
  strategy: string;
  symbol: string;
  totalReturn: number;
  volatility: number;
  sharpeRatio: number;
};

interface RankingPageProps {
  onOpenHistoryBacktest?: (backtestId: number) => void;
}

const MEDAL_BADGE_CLASS: Record<number, string> = {
  1: "border-amber-500/40 bg-amber-400/20 text-amber-700 dark:text-amber-300",
  2: "border-slate-400/40 bg-slate-300/30 text-slate-700 dark:text-slate-200",
  3: "border-orange-500/40 bg-orange-400/20 text-orange-700 dark:text-orange-300",
};

const MEDAL_ROW_CLASS: Record<number, string> = {
  1: "bg-amber-500/10",
  2: "bg-slate-400/10",
  3: "bg-orange-500/10",
};

function metricValue(metrics: Record<string, number>, key: string): number {
  const value = metrics[key];
  return Number.isFinite(value) ? value : 0;
}

export function RankingPage({ onOpenHistoryBacktest }: RankingPageProps) {
  const historyQuery = useQuery({
    queryKey: ["ranking-history"],
    queryFn: async () => {
      const allRuns: BacktestHistoryItem[] = [];
      let offset = 0;

      while (true) {
        const page = await listBacktestHistory({ limit: HISTORY_PAGE_SIZE, offset });
        allRuns.push(...page);
        if (page.length < HISTORY_PAGE_SIZE) {
          break;
        }
        offset += HISTORY_PAGE_SIZE;
      }

      return allRuns;
    },
  });

  const ranking = useMemo<RankingEntry[]>(() => {
    return (historyQuery.data ?? [])
      .map((run) => ({
        backtestId: run.backtest_id,
        strategy: run.strategy.toUpperCase(),
        symbol: run.symbol.toUpperCase(),
        totalReturn: metricValue(run.metrics, "total_return"),
        volatility: metricValue(run.metrics, "volatility"),
        sharpeRatio: metricValue(run.metrics, "sharpe_ratio"),
      }))
      .sort((a, b) => {
        if (b.sharpeRatio !== a.sharpeRatio) {
          return b.sharpeRatio - a.sharpeRatio;
        }
        return b.totalReturn - a.totalReturn;
      })
      .slice(0, MAX_RANKING_ITEMS);
  }, [historyQuery.data]);

  return (
    <Card className="panel-hover">
      <CardHeader>
        <CardTitle>Strategy Ranking</CardTitle>
        <CardDescription>
          Top 10 estratégias ordenadas por Sharpe Ratio (decrescente). Clique em uma linha para abrir o run no
          histórico.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {historyQuery.isLoading ? (
          <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
            Carregando ranking...
          </div>
        ) : historyQuery.isError ? (
          <Alert>{getApiErrorMessage(historyQuery.error)}</Alert>
        ) : ranking.length ? (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Posição</TableHead>
                <TableHead>Estratégia</TableHead>
                <TableHead>Símbolo</TableHead>
                <TableHead className="text-right">Retorno Total</TableHead>
                <TableHead className="text-right">Volatilidade</TableHead>
                <TableHead className="text-right">Sharpe</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranking.map((row, index) => {
                const position = index + 1;
                const badgeClass = MEDAL_BADGE_CLASS[position];
                const rowClass = MEDAL_ROW_CLASS[position];
                return (
                  <TableRow
                    key={row.backtestId}
                    className={[rowClass, "cursor-pointer"].filter(Boolean).join(" ")}
                    role="button"
                    tabIndex={0}
                    aria-label={`Abrir backtest ${row.backtestId} no histórico`}
                    onClick={() => onOpenHistoryBacktest?.(row.backtestId)}
                    onKeyDown={(event) => {
                      if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        onOpenHistoryBacktest?.(row.backtestId);
                      }
                    }}
                  >
                    <TableCell>
                      {badgeClass ? (
                        <Badge variant="outline" className={badgeClass}>
                          #{position}
                        </Badge>
                      ) : (
                        <span className="font-mono text-sm text-muted-foreground">#{position}</span>
                      )}
                    </TableCell>
                    <TableCell className="font-medium">{row.strategy}</TableCell>
                    <TableCell>{row.symbol}</TableCell>
                    <TableCell className="text-right font-mono">{formatPercent(row.totalReturn)}</TableCell>
                    <TableCell className="text-right font-mono">{formatPercent(row.volatility)}</TableCell>
                    <TableCell className="text-right font-mono">{formatRatio(row.sharpeRatio)}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        ) : (
          <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
            Ainda não há backtests suficientes para montar o ranking.
          </div>
        )}
      </CardContent>
    </Card>
  );
}
