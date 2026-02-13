import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatPercent, formatRatio } from "@/lib/format";
import type { Metric } from "@/types/backtest";

const metricDefinitions: Omit<Metric, "value">[] = [
  { key: "cagr", label: "CAGR", format: "percent" },
  { key: "sharpe_ratio", label: "Sharpe", format: "ratio" },
  { key: "sortino_ratio", label: "Sortino", format: "ratio" },
  { key: "max_drawdown", label: "Max Drawdown", format: "percent" },
  { key: "volatility", label: "Volatility", format: "percent" },
  { key: "win_rate", label: "Win Rate", format: "percent" },
  { key: "profit_factor", label: "Profit Factor", format: "ratio" },
];

interface MetricsGridProps {
  metrics: Record<string, number>;
  isLoading: boolean;
}

export function MetricsGrid({ metrics, isLoading }: MetricsGridProps) {
  if (isLoading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: metricDefinitions.length }).map((_, index) => (
          <Card key={index}>
            <CardContent className="p-6">
              <Skeleton className="mb-2 h-4 w-20" />
              <Skeleton className="h-7 w-24" />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      {metricDefinitions.map((metric) => {
        const value = metrics[metric.key] ?? 0;
        return (
          <Card key={metric.key} className="panel-hover border-border/70">
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">{metric.label}</CardTitle>
            </CardHeader>
            <CardContent>
              <p className="font-mono text-2xl font-semibold">
                {metric.format === "percent" ? formatPercent(value) : formatRatio(value)}
              </p>
            </CardContent>
          </Card>
        );
      })}
    </div>
  );
}
