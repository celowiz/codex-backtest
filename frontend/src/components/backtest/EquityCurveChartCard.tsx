import { useCallback, useEffect, useMemo, useState } from "react";
import { Activity } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate } from "@/lib/format";
import type { BenchmarkSeries, SeriesPoint } from "@/types/backtest";

interface EquityCurveChartCardProps {
  equityCurve: SeriesPoint[];
  buyAndHold: SeriesPoint[];
  benchmarks: BenchmarkSeries[];
  isLoading: boolean;
}

interface LineSeriesDefinition {
  key: string;
  label: string;
  color: string;
  data: SeriesPoint[];
}

const palette = ["hsl(var(--primary))", "#22c55e", "#0ea5e9", "#f97316", "#a855f7", "#eab308"];

function toSeriesKey(dataKey: unknown): string | null {
  if (typeof dataKey === "string") {
    return dataKey;
  }
  if (typeof dataKey === "number") {
    return String(dataKey);
  }
  return null;
}

function buildSeries(defs: LineSeriesDefinition[]) {
  const map = new Map<string, Record<string, number | string>>();
  for (const def of defs) {
    for (const point of def.data) {
      const entry = map.get(point.date) ?? { date: point.date };
      entry[def.key] = point.value;
      map.set(point.date, entry);
    }
  }

  return Array.from(map.values()).sort((a, b) => String(a.date).localeCompare(String(b.date)));
}

function toCumulative(series: SeriesPoint[]): SeriesPoint[] {
  if (series.length === 0) {
    return [];
  }
  const base = series[0].value || 0;
  return series.map((point) => ({
    date: point.date,
    value: base === 0 ? 0 : point.value / base - 1,
  }));
}

export function EquityCurveChartCard({ equityCurve, buyAndHold, benchmarks, isLoading }: EquityCurveChartCardProps) {
  const seriesDefinitions = useMemo<LineSeriesDefinition[]>(
    () => [
      { key: "strategy", label: "Strategy", color: palette[0], data: equityCurve },
      { key: "buy_hold", label: "Buy & Hold", color: palette[1], data: buyAndHold },
      ...benchmarks.map((benchmark, index) => ({
        key: `benchmark_${benchmark.symbol}`,
        label: benchmark.symbol,
        color: palette[(index + 2) % palette.length],
        data: benchmark.equity_curve,
      })),
    ],
    [equityCurve, buyAndHold, benchmarks],
  );

  const [hiddenSeriesKeys, setHiddenSeriesKeys] = useState<Set<string>>(() => new Set());

  const seriesKeysSignature = useMemo(() => seriesDefinitions.map((series) => series.key).join("|"), [seriesDefinitions]);

  useEffect(() => {
    if (!seriesKeysSignature) {
      setHiddenSeriesKeys((current) => (current.size === 0 ? current : new Set()));
      return;
    }

    const availableKeys = new Set(seriesKeysSignature.split("|"));
    setHiddenSeriesKeys((current) => {
      const next = new Set<string>();
      let changed = false;

      for (const key of current) {
        if (availableKeys.has(key)) {
          next.add(key);
        } else {
          changed = true;
        }
      }

      return changed ? next : current;
    });
  }, [seriesKeysSignature]);

  const toggleSeriesVisibility = useCallback((dataKey: unknown) => {
    const key = toSeriesKey(dataKey);
    if (!key) {
      return;
    }

    setHiddenSeriesKeys((current) => {
      const next = new Set(current);
      if (next.has(key)) {
        next.delete(key);
      } else {
        next.add(key);
      }
      return next;
    });
  }, []);

  const legendFormatter = useCallback(
    (value: string | number, entry: { dataKey?: unknown }) => {
      const key = toSeriesKey(entry.dataKey);
      const isHidden = key ? hiddenSeriesKeys.has(key) : false;

      return (
        <span style={{ opacity: isHidden ? 0.45 : 1, textDecoration: isHidden ? "line-through" : "none" }}>
          {String(value)}
        </span>
      );
    },
    [hiddenSeriesKeys],
  );

  const equityData = useMemo(() => buildSeries(seriesDefinitions), [seriesDefinitions]);
  const cumulativeDefinitions = useMemo(
    () =>
      seriesDefinitions.map((def) => ({
        ...def,
        data: toCumulative(def.data),
      })),
    [seriesDefinitions],
  );
  const cumulativeData = useMemo(() => buildSeries(cumulativeDefinitions), [cumulativeDefinitions]);

  return (
    <Card className="panel-hover h-full">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Activity className="h-4 w-4 text-primary" />
          <CardTitle>Equity Curve & Benchmark Comparison</CardTitle>
        </div>
        <CardDescription>Strategy equity versus buy-and-hold and selected benchmarks.</CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <Skeleton className="h-[620px] w-full" />
        ) : equityCurve.length === 0 ? (
          <div className="flex h-[620px] items-center justify-center rounded-md border border-dashed border-border text-sm text-muted-foreground">
            Run a backtest to visualize the equity curve and benchmarks.
          </div>
        ) : (
          <div className="grid h-[620px] grid-rows-[3fr_2fr] gap-4">
            <div className="h-full w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={equityData} margin={{ top: 8, right: 16, left: 4, bottom: 8 }} syncId="equity">
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                  <XAxis
                    dataKey="date"
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                    tickFormatter={(value) => formatDate(value)}
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                    tickFormatter={(value) => Number(value).toLocaleString()}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "0.6rem",
                      border: "1px solid hsl(var(--border))",
                      backgroundColor: "hsl(var(--card))",
                      color: "hsl(var(--card-foreground))",
                    }}
                    formatter={(value: number) => value.toLocaleString(undefined, { maximumFractionDigits: 2 })}
                    labelFormatter={(value) => formatDate(String(value))}
                  />
                  <Legend
                    wrapperStyle={{ fontSize: 12, cursor: "pointer" }}
                    onClick={(entry) => toggleSeriesVisibility(entry?.dataKey)}
                    formatter={legendFormatter}
                  />
                  {seriesDefinitions.map((series) => (
                    <Line
                      key={series.key}
                      type="monotone"
                      dataKey={series.key}
                      name={series.label}
                      stroke={series.color}
                      dot={false}
                      strokeWidth={2}
                      hide={hiddenSeriesKeys.has(series.key)}
                      isAnimationActive
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="h-full w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={cumulativeData} margin={{ top: 8, right: 16, left: 4, bottom: 8 }} syncId="equity">
                  <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                  <XAxis
                    dataKey="date"
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                    tickFormatter={(value) => formatDate(value)}
                  />
                  <YAxis
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }}
                    tickFormatter={(value) => `${(Number(value) * 100).toFixed(1)}%`}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "0.6rem",
                      border: "1px solid hsl(var(--border))",
                      backgroundColor: "hsl(var(--card))",
                      color: "hsl(var(--card-foreground))",
                    }}
                    formatter={(value: number) => `${(value * 100).toFixed(2)}%`}
                    labelFormatter={(value) => formatDate(String(value))}
                  />
                  <Legend
                    wrapperStyle={{ fontSize: 12, cursor: "pointer" }}
                    onClick={(entry) => toggleSeriesVisibility(entry?.dataKey)}
                    formatter={legendFormatter}
                  />
                  {cumulativeDefinitions.map((series) => (
                    <Line
                      key={series.key}
                      type="monotone"
                      dataKey={series.key}
                      name={series.label}
                      stroke={series.color}
                      dot={false}
                      strokeWidth={2}
                      hide={hiddenSeriesKeys.has(series.key)}
                      isAnimationActive
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
