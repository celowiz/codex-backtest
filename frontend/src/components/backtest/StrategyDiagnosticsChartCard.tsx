import { CandlestickChart } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Customized,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate } from "@/lib/format";
import type { CandlePoint, IndicatorSeries, SeriesPoint } from "@/types/backtest";

interface StrategyDiagnosticsChartCardProps {
  candles: CandlePoint[];
  indicator: IndicatorSeries | null;
  indicators: IndicatorSeries[];
  equityCurve: SeriesPoint[];
  signals: SeriesPoint[];
  shares: SeriesPoint[];
  isLoading: boolean;
}

interface ChartIndicator extends IndicatorSeries {
  dataKey: string;
  placement: "overlay_price" | "separate";
}

interface DiagnosticsPoint {
  date: string;
  open?: number;
  high?: number;
  low?: number;
  close?: number;
  volume?: number;
  drawdown?: number;
  signal?: number;
  shares?: number;
  signalPositive?: number;
  signalNeutral?: number;
  signalNegative?: number;
  sharesPositive?: number;
  sharesNeutral?: number;
  sharesNegative?: number;
  [key: string]: string | number | null | undefined;
}

const upColor = "#22c55e";
const neutralColor = "#eab308";
const downColor = "#ef4444";
const overlayPalette = ["#0ea5e9", "#f59e0b", "#a855f7", "#14b8a6"];
const separatePalette = ["hsl(var(--primary))", "#14b8a6", "#f59e0b", "#a855f7"];
const signalNeutralBand = 0.12;

function StateLegendOverlay() {
  return (
    <div className="pointer-events-none absolute right-2 top-2 z-10 rounded-md border border-border/60 bg-background/85 px-2 py-1 text-[10px] text-muted-foreground backdrop-blur-sm">
      <div className="flex items-center gap-2">
        <span className="inline-flex items-center gap-1">
          <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: upColor }} />
          +1
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: neutralColor }} />
          0
        </span>
        <span className="inline-flex items-center gap-1">
          <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: downColor }} />
          -1
        </span>
      </div>
    </div>
  );
}

function CandleTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ payload: DiagnosticsPoint }>;
  label?: string | number;
}) {
  if (!active || !payload?.length) {
    return null;
  }

  const data = payload[0]?.payload;
  if (!data) {
    return null;
  }

  return (
    <div className="rounded-lg border border-border bg-card px-3 py-2 text-xs text-card-foreground shadow-sm">
      <div className="font-medium">{label ? formatDate(String(label)) : ""}</div>
      <div className="mt-1 flex flex-col gap-0.5">
        <span>O: {data.open?.toLocaleString(undefined, { maximumFractionDigits: 4 }) ?? "-"}</span>
        <span>H: {data.high?.toLocaleString(undefined, { maximumFractionDigits: 4 }) ?? "-"}</span>
        <span>L: {data.low?.toLocaleString(undefined, { maximumFractionDigits: 4 }) ?? "-"}</span>
        <span>C: {data.close?.toLocaleString(undefined, { maximumFractionDigits: 4 }) ?? "-"}</span>
      </div>
    </div>
  );
}

function CandleLayer(props: {
  data?: DiagnosticsPoint[];
  xAxisMap?: Record<string, { scale: (value: string) => number }>;
  yAxisMap?: Record<string, { scale: (value: number) => number }>;
}) {
  const { data, xAxisMap, yAxisMap } = props;
  if (!data || !xAxisMap || !yAxisMap) {
    return null;
  }

  const xAxis = Object.values(xAxisMap)[0];
  const yAxis = Object.values(yAxisMap)[0];
  if (!xAxis || !yAxis) {
    return null;
  }

  const xScale = xAxis.scale;
  const yScale = yAxis.scale;
  const scaleWithBandwidth = xScale as unknown as { bandwidth?: () => number };
  const bandSize = typeof scaleWithBandwidth.bandwidth === "function" ? scaleWithBandwidth.bandwidth() : 12;
  const candleWidth = Math.max(2, bandSize * 0.6);

  return (
    <g>
      {data.map((entry) => {
        if (
          entry.open === undefined ||
          entry.high === undefined ||
          entry.low === undefined ||
          entry.close === undefined
        ) {
          return null;
        }

        const x = xScale(entry.date);
        if (!Number.isFinite(x)) {
          return null;
        }

        const wickX = x + bandSize / 2;
        const high = yScale(entry.high);
        const low = yScale(entry.low);
        const open = yScale(entry.open);
        const close = yScale(entry.close);
        const isUp = entry.close >= entry.open;
        const color = isUp ? upColor : downColor;
        const bodyTop = Math.min(open, close);
        const bodyHeight = Math.max(Math.abs(close - open), 1);
        const bodyX = x + (bandSize - candleWidth) / 2;

        return (
          <g key={`candle-${entry.date}`}>
            <line x1={wickX} x2={wickX} y1={high} y2={low} stroke={color} strokeWidth={1} />
            <rect x={bodyX} y={bodyTop} width={candleWidth} height={bodyHeight} fill={color} stroke={color} />
          </g>
        );
      })}
    </g>
  );
}

function detectPlacement(indicator: IndicatorSeries): "overlay_price" | "separate" {
  if (indicator.placement === "overlay_price" || indicator.placement === "separate") {
    return indicator.placement;
  }

  const normalizedName = indicator.name.toLowerCase();
  return normalizedName.includes("ma") ? "overlay_price" : "separate";
}

function normalizeIndicators(indicator: IndicatorSeries | null, indicators: IndicatorSeries[]): ChartIndicator[] {
  const source = indicators.length > 0 ? indicators : indicator ? [indicator] : [];
  return source.map((item, index) => ({
    ...item,
    placement: detectPlacement(item),
    dataKey: `indicator_${index}`,
  }));
}

function separateIndicatorStroke(indicator: ChartIndicator, index: number): string {
  const normalizedName = indicator.name.toLowerCase();

  if (normalizedName.includes("didi fast needle") || normalizedName.includes("fast needle")) {
    return upColor;
  }
  if (normalizedName.includes("didi slow needle") || normalizedName.includes("slow needle")) {
    return downColor;
  }

  return separatePalette[index % separatePalette.length];
}

function buildDiagnosticsData(
  candles: CandlePoint[],
  indicators: ChartIndicator[],
  equityCurve: SeriesPoint[],
  signals: SeriesPoint[],
  shares: SeriesPoint[],
) {
  const map = new Map<string, DiagnosticsPoint>();
  const maxAbsShares = shares.reduce((maxValue, point) => Math.max(maxValue, Math.abs(point.value)), 0);
  const sharesNeutralBand = maxAbsShares > 0 ? maxAbsShares * 0.03 : 0.12;

  for (const candle of candles) {
    map.set(candle.date, {
      date: candle.date,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close,
      volume: candle.volume,
    });
  }

  for (const indicator of indicators) {
    for (const point of indicator.series) {
      const entry = map.get(point.date) ?? { date: point.date };
      entry[indicator.dataKey] = point.value;
      map.set(point.date, entry);
    }
  }

  let runningPeak = 0;
  for (const point of [...equityCurve].sort((a, b) => a.date.localeCompare(b.date))) {
    runningPeak = Math.max(runningPeak, point.value);
    const drawdown = runningPeak > 0 ? Math.min(point.value / runningPeak - 1, 0) : 0;
    const entry = map.get(point.date) ?? { date: point.date };
    entry.drawdown = drawdown;
    map.set(point.date, entry);
  }

  for (const point of signals) {
    const entry = map.get(point.date) ?? { date: point.date };
    entry.signal = point.value;
    if (point.value > 0) {
      entry.signalPositive = 1;
      entry.signalNeutral = undefined;
      entry.signalNegative = undefined;
    } else if (point.value < 0) {
      entry.signalPositive = undefined;
      entry.signalNeutral = undefined;
      entry.signalNegative = -1;
    } else {
      entry.signalPositive = undefined;
      entry.signalNeutral = signalNeutralBand;
      entry.signalNegative = undefined;
    }
    map.set(point.date, entry);
  }

  for (const point of shares) {
    const entry = map.get(point.date) ?? { date: point.date };
    entry.shares = point.value;
    if (point.value > 0) {
      entry.sharesPositive = point.value;
      entry.sharesNeutral = undefined;
      entry.sharesNegative = undefined;
    } else if (point.value < 0) {
      entry.sharesPositive = undefined;
      entry.sharesNeutral = undefined;
      entry.sharesNegative = point.value;
    } else {
      entry.sharesPositive = undefined;
      entry.sharesNeutral = sharesNeutralBand;
      entry.sharesNegative = undefined;
    }
    map.set(point.date, entry);
  }

  return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
}

export function StrategyDiagnosticsChartCard({
  candles,
  indicator,
  indicators,
  equityCurve,
  signals,
  shares,
  isLoading,
}: StrategyDiagnosticsChartCardProps) {
  const normalizedIndicators = normalizeIndicators(indicator, indicators);
  const overlayIndicators = normalizedIndicators.filter((item) => item.placement === "overlay_price");
  const separateIndicators = normalizedIndicators.filter((item) => item.placement === "separate");
  const separateIndicatorLevelSource = separateIndicators[0] ?? null;
  const data = buildDiagnosticsData(candles, normalizedIndicators, equityCurve, signals, shares);
  const minDrawdown = data.reduce((minValue, point) => Math.min(minValue, point.drawdown ?? 0), 0);
  const minDrawdownDomain = minDrawdown < 0 ? minDrawdown : -0.01;

  const indicatorLabel =
    separateIndicators.length > 0 ? separateIndicators.map((item) => item.name.toUpperCase()).join(" | ") : "Indicator";
  const overbought = separateIndicatorLevelSource?.levels?.overbought;
  const oversold = separateIndicatorLevelSource?.levels?.oversold;
  const hasRsiLevels = typeof overbought === "number" && typeof oversold === "number";
  const hasSeparateIndicator = separateIndicators.length > 0;

  return (
    <Card className="panel-hover">
      <CardHeader>
        <div className="flex items-center gap-2">
          <CandlestickChart className="h-4 w-4 text-primary" />
          <CardTitle>Market & Strategy Diagnostics</CardTitle>
        </div>
        <CardDescription>
          Candlesticks, technical indicators, drawdown, trading signal, and position sizing for the backtest window.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <Skeleton className="h-[860px] w-full" />
        ) : data.length === 0 ? (
          <div className="flex h-[860px] items-center justify-center rounded-md border border-dashed border-border text-sm text-muted-foreground">
            Run a backtest to visualize market diagnostics.
          </div>
        ) : (
          <div
            className={[
              "grid h-[860px] gap-4",
              hasSeparateIndicator ? "grid-rows-[2fr_1fr_1fr_1fr_1fr]" : "grid-rows-[2fr_1fr_1fr_1fr]",
            ].join(" ")}
          >
            <div className="h-full w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 8 }} syncId="backtest-diagnostics">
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
                  <Tooltip content={<CandleTooltip />} />
                  <Line dataKey="close" stroke="transparent" dot={false} activeDot={{ r: 4 }} />
                  {overlayIndicators.map((item, index) => (
                    <Line
                      key={item.dataKey}
                      type="monotone"
                      dataKey={item.dataKey}
                      stroke={overlayPalette[index % overlayPalette.length]}
                      dot={false}
                      strokeWidth={2}
                    />
                  ))}
                  <Customized component={CandleLayer} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            {hasSeparateIndicator ? (
              <div className="h-full w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data} margin={{ top: 8, right: 16, left: 4, bottom: 8 }} syncId="backtest-diagnostics">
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
                      domain={hasRsiLevels ? [0, 100] : ["auto", "auto"]}
                    />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "0.6rem",
                        border: "1px solid hsl(var(--border))",
                        backgroundColor: "hsl(var(--card))",
                        color: "hsl(var(--card-foreground))",
                      }}
                      labelFormatter={(value) => formatDate(String(value))}
                      formatter={(value) =>
                        typeof value === "number" && Number.isFinite(value) ? value.toFixed(2) : "-"
                      }
                    />
                    {typeof overbought === "number" ? (
                      <ReferenceLine y={overbought} stroke={downColor} strokeDasharray="4 4" />
                    ) : null}
                    {typeof oversold === "number" ? (
                      <ReferenceLine y={oversold} stroke={upColor} strokeDasharray="4 4" />
                    ) : null}
                    {separateIndicators.map((item, index) => (
                      <Line
                        key={item.dataKey}
                        type="monotone"
                        dataKey={item.dataKey}
                        name={item.name}
                        stroke={separateIndicatorStroke(item, index)}
                        dot={false}
                        strokeWidth={2}
                      />
                    ))}
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : null}

            <div className="relative h-full w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={data}
                  margin={{ top: 8, right: 16, left: 4, bottom: 8 }}
                  syncId="backtest-diagnostics"
                >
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
                    domain={[minDrawdownDomain, 0]}
                    tickFormatter={(value) => `${(Number(value) * 100).toFixed(0)}%`}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "0.6rem",
                      border: "1px solid hsl(var(--border))",
                      backgroundColor: "hsl(var(--card))",
                      color: "hsl(var(--card-foreground))",
                    }}
                    labelFormatter={(value) => formatDate(String(value))}
                    formatter={(value: number) => `${(value * 100).toFixed(2)}%`}
                  />
                  <ReferenceLine y={0} stroke="hsl(var(--border))" />
                  <Area
                    type="monotone"
                    dataKey="drawdown"
                    name="Drawdown"
                    stroke={downColor}
                    fill="#fca5a5"
                    fillOpacity={0.45}
                    baseValue={0}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div className="relative h-full w-full">
              <StateLegendOverlay />
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={data}
                  margin={{ top: 8, right: 16, left: 4, bottom: 8 }}
                  syncId="backtest-diagnostics"
                >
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
                    domain={[-1.2, 1.2]}
                    ticks={[-1, 0, 1]}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "0.6rem",
                      border: "1px solid hsl(var(--border))",
                      backgroundColor: "hsl(var(--card))",
                      color: "hsl(var(--card-foreground))",
                    }}
                    labelFormatter={(value) => formatDate(String(value))}
                  />
                  <ReferenceLine y={0} stroke="hsl(var(--border))" />
                  <Area
                    type="stepAfter"
                    dataKey="signalPositive"
                    name="+1"
                    stroke={upColor}
                    fill={upColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="stepAfter"
                    dataKey="signalNeutral"
                    name="0"
                    stroke={neutralColor}
                    fill={neutralColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="stepAfter"
                    dataKey="signalNegative"
                    name="-1"
                    stroke={downColor}
                    fill={downColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div className="h-full w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={data}
                  margin={{ top: 8, right: 16, left: 4, bottom: 8 }}
                  syncId="backtest-diagnostics"
                >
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
                    domain={["auto", "auto"]}
                    tickFormatter={(value) => Number(value).toLocaleString()}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "0.6rem",
                      border: "1px solid hsl(var(--border))",
                      backgroundColor: "hsl(var(--card))",
                      color: "hsl(var(--card-foreground))",
                    }}
                    labelFormatter={(value) => formatDate(String(value))}
                    formatter={(value: number) => Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 })}
                  />
                  <ReferenceLine y={0} stroke="hsl(var(--border))" />
                  <Area
                    type="stepAfter"
                    dataKey="sharesPositive"
                    name="+1"
                    stroke={upColor}
                    fill={upColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="stepAfter"
                    dataKey="sharesNeutral"
                    name="0"
                    stroke={neutralColor}
                    fill={neutralColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                  <Area
                    type="stepAfter"
                    dataKey="sharesNegative"
                    name="-1"
                    stroke={downColor}
                    fill={downColor}
                    fillOpacity={0.35}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        )}
        {hasSeparateIndicator ? (
          <div className="mt-3 text-xs text-muted-foreground">
            {hasRsiLevels ? `${indicatorLabel} with oversold/overbought levels.` : `${indicatorLabel} indicator series.`}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
