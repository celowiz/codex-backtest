import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Activity, FlaskConical, History as HistoryIcon, Play } from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  createOptimizationRun,
  getApiErrorMessage,
  getJobStatus,
  getOptimizationSummary,
  getOptimizationVisualization,
  getStrategyCatalog,
  listOptimizationTrials,
} from "@/lib/api";
import type { OptimizationRequest } from "@/types/optimization";
import type { StrategyDefinition, StrategyTemplate, StrategyType } from "@/types/strategy";

interface OptimizationPageProps {
  defaults?: {
    symbol: string;
    benchmarkSymbols: string[];
    period: number;
    oversold: number;
    overbought: number;
    longOnly: boolean;
    initialCapital: number;
    commission: number;
    slippage: number;
  };
  selectedTemplate?: StrategyTemplate | null;
  onOpenHistory?: () => void;
}

interface NumericRangeInput {
  key: string;
  label: string;
  type: "int" | "float";
  low: number;
  high: number;
  step: number;
  min?: number;
  max?: number;
}

interface ActiveOptimizationRun {
  studyId: string;
  jobId: string;
  status: string;
}

const METRIC_OPTIONS = [
  { value: "sharpe_ratio", label: "Sharpe Ratio" },
  { value: "sortino_ratio", label: "Sortino Ratio" },
  { value: "cagr", label: "CAGR" },
  { value: "total_return", label: "Total Return" },
  { value: "volatility", label: "Volatility" },
  { value: "max_drawdown", label: "Max Drawdown" },
  { value: "profit_factor", label: "Profit Factor" },
  { value: "win_rate", label: "Win Rate" },
] as const;

const fallbackDefinitions: StrategyDefinition[] = [
  {
    key: "rsi",
    label: "RSI Mean Reversion",
    description: "Generates entries from RSI oversold/overbought zones.",
    parameters: [
      { key: "period", label: "RSI Period", type: "int", required: true, min: 2, max: 200, step: 1, default: 14 },
      { key: "oversold", label: "Oversold", type: "float", required: true, min: 1, max: 99, step: 1, default: 30 },
      { key: "overbought", label: "Overbought", type: "float", required: true, min: 1, max: 99, step: 1, default: 70 },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
  {
    key: "price_vs_ma",
    label: "Price vs Moving Average",
    description: "Signals long or short depending on whether price is above or below a moving average.",
    parameters: [
      { key: "period", label: "MA Period", type: "int", required: true, min: 2, max: 300, step: 1, default: 20 },
      {
        key: "ma_type",
        label: "MA Type",
        type: "select",
        required: true,
        default: "sma",
        options: [
          { value: "sma", label: "Simple Moving Average (SMA)" },
          { value: "ema", label: "Exponential Moving Average (EMA)" },
          { value: "weighted_ewma", label: "Weighted EWMA (WMA)" },
        ],
      },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
  {
    key: "ma_crossover",
    label: "Moving Average Crossover",
    description: "Uses fast and slow moving-average relationship as trend signal.",
    parameters: [
      { key: "fast_period", label: "Fast MA Period", type: "int", required: true, min: 2, max: 200, step: 1, default: 10 },
      { key: "slow_period", label: "Slow MA Period", type: "int", required: true, min: 3, max: 400, step: 1, default: 30 },
      {
        key: "ma_type",
        label: "MA Type",
        type: "select",
        required: true,
        default: "sma",
        options: [
          { value: "sma", label: "Simple Moving Average (SMA)" },
          { value: "ema", label: "Exponential Moving Average (EMA)" },
          { value: "weighted_ewma", label: "Weighted EWMA (WMA)" },
        ],
      },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
  {
    key: "didi_needle",
    label: "Didi Needle",
    description: "Normalizes short and long moving averages by a base moving average and trades their crossover.",
    parameters: [
      { key: "short_period", label: "Short MA Period", type: "int", required: true, min: 2, max: 120, step: 1, default: 3 },
      { key: "base_period", label: "Base MA Period", type: "int", required: true, min: 3, max: 200, step: 1, default: 8 },
      { key: "long_period", label: "Long MA Period", type: "int", required: true, min: 4, max: 400, step: 1, default: 20 },
      {
        key: "ma_type",
        label: "MA Type",
        type: "select",
        required: true,
        default: "sma",
        options: [
          { value: "sma", label: "Simple Moving Average (SMA)" },
          { value: "ema", label: "Exponential Moving Average (EMA)" },
          { value: "weighted_ewma", label: "Weighted EWMA (WMA)" },
        ],
      },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
  {
    key: "macd",
    label: "MACD Crossover",
    description: "Generates trend-following entries from MACD line and signal line crossovers.",
    parameters: [
      { key: "fast_period", label: "Fast EMA Period", type: "int", required: true, min: 2, max: 100, step: 1, default: 12 },
      { key: "slow_period", label: "Slow EMA Period", type: "int", required: true, min: 3, max: 200, step: 1, default: 26 },
      { key: "signal_period", label: "Signal EMA Period", type: "int", required: true, min: 2, max: 100, step: 1, default: 9 },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
  {
    key: "bollinger_bands",
    label: "Bollinger Bands Mean Reversion",
    description: "Buys near lower band extremes and exits or shorts near upper band extremes.",
    parameters: [
      { key: "period", label: "Band Period", type: "int", required: true, min: 2, max: 300, step: 1, default: 20 },
      { key: "std_dev_multiplier", label: "Std Dev Multiplier", type: "float", required: true, min: 0.1, max: 5.0, step: 0.1, default: 2.0 },
      {
        key: "ma_type",
        label: "Midline MA Type",
        type: "select",
        required: true,
        default: "sma",
        options: [
          { value: "sma", label: "Simple Moving Average (SMA)" },
          { value: "ema", label: "Exponential Moving Average (EMA)" },
          { value: "weighted_ewma", label: "Weighted EWMA (WMA)" },
        ],
      },
      { key: "long_only", label: "Long Only", type: "boolean", required: false, default: true },
    ],
  },
];

function clamp(value: number, min?: number, max?: number): number {
  if (!Number.isFinite(value)) {
    return min ?? 0;
  }
  const minSafe = min ?? value;
  const maxSafe = max ?? value;
  return Math.min(Math.max(value, minSafe), maxSafe);
}

function buildDefaultRange(
  parameter: StrategyDefinition["parameters"][number],
  baseValue: number,
): Pick<NumericRangeInput, "low" | "high" | "step"> {
  const step = Number(parameter.step ?? (parameter.type === "int" ? 1 : 0.5));
  const min = parameter.min;
  const max = parameter.max;
  const lower = clamp(baseValue - step * 10, min, max);
  const upper = clamp(baseValue + step * 10, min, max);
  let low = Math.min(lower, upper);
  let high = Math.max(lower, upper);

  if (low === high) {
    high = clamp(high + step, min, max);
    low = clamp(low - step, min, max);
  }

  if (parameter.type === "int") {
    low = Math.trunc(low);
    high = Math.trunc(high);
  }

  return {
    low,
    high,
    step: parameter.type === "int" ? Math.max(1, Math.trunc(step)) : step,
  };
}

function formatMetric(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "-";
  }
  return value.toFixed(4);
}

function statusVariant(status: string): "default" | "secondary" | "outline" {
  if (status === "success") {
    return "default";
  }
  if (status === "failure") {
    return "secondary";
  }
  return "outline";
}

export function OptimizationPage({ defaults, selectedTemplate, onOpenHistory }: OptimizationPageProps) {
  const catalogQuery = useQuery({
    queryKey: ["strategy-catalog"],
    queryFn: getStrategyCatalog,
  });

  const definitions = catalogQuery.data?.definitions?.length ? catalogQuery.data.definitions : fallbackDefinitions;

  const [symbol, setSymbol] = useState(defaults?.symbol ?? "AAPL");
  const [strategy, setStrategy] = useState<StrategyType>(selectedTemplate?.strategy ?? "rsi");
  const [objectiveMetric, setObjectiveMetric] = useState<string>("sharpe_ratio");
  const [direction, setDirection] = useState<"maximize" | "minimize">("maximize");
  const [nTrials, setNTrials] = useState<number>(25);
  const [initialCapital, setInitialCapital] = useState<number>(defaults?.initialCapital ?? 100000);
  const [commission, setCommission] = useState<number>(defaults?.commission ?? 0.001);
  const [slippage, setSlippage] = useState<number>(defaults?.slippage ?? 0.0005);
  const [longOnly, setLongOnly] = useState<boolean>(defaults?.longOnly ?? true);
  const [benchmarkSymbol, setBenchmarkSymbol] = useState<string>(defaults?.benchmarkSymbols?.[0] ?? "");
  const [fixedParameters, setFixedParameters] = useState<Record<string, unknown>>({});
  const [ranges, setRanges] = useState<NumericRangeInput[]>([]);
  const [activeRun, setActiveRun] = useState<ActiveOptimizationRun | null>(null);

  const currentDefinition = useMemo(
    () => definitions.find((item) => item.key === strategy) ?? definitions[0] ?? fallbackDefinitions[0],
    [definitions, strategy],
  );

  useEffect(() => {
    if (!selectedTemplate) {
      return;
    }
    setStrategy(selectedTemplate.strategy);
  }, [selectedTemplate?.id]);

  useEffect(() => {
    const selectedTemplateMatchesStrategy =
      selectedTemplate && selectedTemplate.strategy === strategy ? selectedTemplate : null;

    const nextFixedParameters: Record<string, unknown> = {};
    const nextRanges: NumericRangeInput[] = [];
    let nextLongOnly = defaults?.longOnly ?? true;

    for (const parameter of currentDefinition.parameters) {
      const templateValue = selectedTemplateMatchesStrategy?.parameters[parameter.key];
      if (parameter.type === "boolean") {
        if (parameter.key === "long_only") {
          nextLongOnly = Boolean(templateValue ?? parameter.default);
        } else {
          nextFixedParameters[parameter.key] = Boolean(templateValue ?? parameter.default);
        }
        continue;
      }

      if (parameter.type === "select") {
        nextFixedParameters[parameter.key] = String(templateValue ?? parameter.default);
        continue;
      }

      const templateNumber = Number(templateValue);
      const defaultNumber = Number(parameter.default);
      const baseValue = Number.isFinite(templateNumber) ? templateNumber : defaultNumber;
      const range = buildDefaultRange(parameter, baseValue);
      nextRanges.push({
        key: parameter.key,
        label: parameter.label,
        type: parameter.type,
        low: range.low,
        high: range.high,
        step: range.step,
        min: parameter.min,
        max: parameter.max,
      });
    }

    setLongOnly(nextLongOnly);
    setFixedParameters(nextFixedParameters);
    setRanges(nextRanges);
  }, [currentDefinition, defaults?.longOnly, selectedTemplate?.id, strategy]);

  const validationIssues = useMemo(() => {
    const issues: string[] = [];

    if (!symbol.trim()) {
      issues.push("Symbol is required.");
    }
    if (!ranges.length) {
      issues.push("At least one numeric strategy parameter is required for optimization.");
    }
    if (!Number.isFinite(nTrials) || nTrials < 1 || nTrials > 500) {
      issues.push("n_trials must be between 1 and 500.");
    }
    if (!Number.isFinite(initialCapital) || initialCapital <= 0) {
      issues.push("Initial capital must be positive.");
    }
    if (!Number.isFinite(commission) || commission < 0) {
      issues.push("Commission cannot be negative.");
    }
    if (!Number.isFinite(slippage) || slippage < 0) {
      issues.push("Slippage cannot be negative.");
    }

    for (const range of ranges) {
      if (!Number.isFinite(range.low) || !Number.isFinite(range.high) || !Number.isFinite(range.step)) {
        issues.push(`Range for ${range.label} has invalid numbers.`);
        continue;
      }
      if (range.step <= 0) {
        issues.push(`Step for ${range.label} must be greater than zero.`);
      }
      if (range.low > range.high) {
        issues.push(`Low must be <= high for ${range.label}.`);
      }
      if (range.min !== undefined && range.low < range.min) {
        issues.push(`${range.label} low is below the minimum supported value.`);
      }
      if (range.max !== undefined && range.high > range.max) {
        issues.push(`${range.label} high is above the maximum supported value.`);
      }
    }

    if (strategy === "rsi") {
      const oversold = ranges.find((item) => item.key === "oversold");
      const overbought = ranges.find((item) => item.key === "overbought");
      if (oversold && overbought && oversold.high >= overbought.low) {
        issues.push("For RSI, oversold high must be below overbought low.");
      }
    }

    if (strategy === "ma_crossover") {
      const fast = ranges.find((item) => item.key === "fast_period");
      const slow = ranges.find((item) => item.key === "slow_period");
      if (fast && slow && fast.high >= slow.low) {
        issues.push("For MA Crossover, fast high must be below slow low.");
      }
    }

    if (strategy === "didi_needle") {
      const shortPeriod = ranges.find((item) => item.key === "short_period");
      const basePeriod = ranges.find((item) => item.key === "base_period");
      const longPeriod = ranges.find((item) => item.key === "long_period");
      if (
        shortPeriod &&
        basePeriod &&
        longPeriod &&
        (shortPeriod.high >= basePeriod.low || basePeriod.high >= longPeriod.low)
      ) {
        issues.push("For Didi Needle, short high < base low and base high < long low.");
      }
    }

    if (strategy === "macd") {
      const fast = ranges.find((item) => item.key === "fast_period");
      const slow = ranges.find((item) => item.key === "slow_period");
      if (fast && slow && fast.high >= slow.low) {
        issues.push("For MACD, fast high must be below slow low.");
      }
    }

    return issues;
  }, [commission, initialCapital, nTrials, ranges, slippage, strategy, symbol]);

  const createOptimizationMutation = useMutation({
    mutationFn: (payload: OptimizationRequest) => createOptimizationRun(payload),
    onSuccess: (response) => {
      setActiveRun({
        studyId: response.study_id,
        jobId: response.job_id,
        status: response.status,
      });
    },
  });

  const currentJobStatusQuery = useQuery({
    queryKey: ["optimization-job-status", activeRun?.jobId],
    queryFn: () => getJobStatus(String(activeRun?.jobId)),
    enabled: Boolean(activeRun?.jobId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "success" || status === "failure" ? false : 2000;
    },
  });

  const optimizationSummaryQuery = useQuery({
    queryKey: ["optimization-summary", activeRun?.studyId],
    queryFn: () => getOptimizationSummary(String(activeRun?.studyId)),
    enabled: Boolean(activeRun?.studyId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "success" || status === "failure" ? false : 2500;
    },
  });

  const optimizationTrialsQuery = useQuery({
    queryKey: ["optimization-trials", activeRun?.studyId],
    queryFn: () => listOptimizationTrials(String(activeRun?.studyId)),
    enabled: Boolean(activeRun?.studyId),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "success" || status === "failure" ? false : 2500;
    },
  });

  const optimizationVisualizationQuery = useQuery({
    queryKey: ["optimization-visualization", activeRun?.studyId],
    queryFn: () => getOptimizationVisualization(String(activeRun?.studyId)),
    enabled: Boolean(activeRun?.studyId),
    refetchInterval: 2500,
  });

  const chartData = useMemo(
    () =>
      (optimizationVisualizationQuery.data?.points ?? []).map((item) => ({
        trial: item.trial_number,
        value: item.value,
        best: item.best_so_far,
      })),
    [optimizationVisualizationQuery.data],
  );

  const submitOptimization = () => {
    if (validationIssues.length > 0) {
      return;
    }

    const parameterSpace: OptimizationRequest["parameter_space"] = {};
    for (const range of ranges) {
      if (range.type === "int") {
        parameterSpace[range.key] = {
          type: "int",
          low: Math.trunc(range.low),
          high: Math.trunc(range.high),
          step: Math.max(1, Math.trunc(range.step)),
        };
      } else {
        parameterSpace[range.key] = {
          type: "float",
          low: range.low,
          high: range.high,
          step: range.step,
        };
      }
    }

    createOptimizationMutation.mutate({
      symbol: symbol.trim().toUpperCase(),
      strategy,
      parameter_space: parameterSpace,
      fixed_parameters: fixedParameters,
      long_only: longOnly,
      commission,
      slippage,
      initial_capital: initialCapital,
      benchmark_symbol: benchmarkSymbol.trim().toUpperCase() || undefined,
      objective_metric: objectiveMetric,
      direction,
      n_trials: Math.trunc(nTrials),
    });
  };

  const resolvedStatus = currentJobStatusQuery.data?.status ?? activeRun?.status ?? "-";
  const isRunning = resolvedStatus === "queued" || resolvedStatus === "running";

  return (
    <div className="grid gap-6 xl:grid-cols-[430px_1fr]">
      <Card className="panel-hover">
        <CardHeader>
          <div className="flex items-center gap-2">
            <FlaskConical className="h-4 w-4 text-primary" />
            <CardTitle>Optimization Setup</CardTitle>
          </div>
          <CardDescription>Configure Optuna search space and launch asynchronous optimization jobs.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {catalogQuery.isError ? <Alert>{getApiErrorMessage(catalogQuery.error)}</Alert> : null}

          <div className="space-y-1.5">
            <Label htmlFor="optimization-symbol">Symbol</Label>
            <Input
              id="optimization-symbol"
              value={symbol}
              onChange={(event) => setSymbol(event.target.value.toUpperCase())}
              placeholder="AAPL"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="optimization-strategy">Strategy</Label>
            <Select
              id="optimization-strategy"
              value={strategy}
              onChange={(event) => setStrategy(event.target.value as StrategyType)}
            >
              {definitions.map((definition) => (
                <option key={definition.key} value={definition.key}>
                  {definition.label}
                </option>
              ))}
            </Select>
            <p className="text-xs text-muted-foreground">{currentDefinition.description}</p>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="optimization-objective">Objective Metric</Label>
              <Select
                id="optimization-objective"
                value={objectiveMetric}
                onChange={(event) => setObjectiveMetric(event.target.value)}
              >
                {METRIC_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="optimization-direction">Direction</Label>
              <Select
                id="optimization-direction"
                value={direction}
                onChange={(event) => setDirection(event.target.value as "maximize" | "minimize")}
              >
                <option value="maximize">Maximize</option>
                <option value="minimize">Minimize</option>
              </Select>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="optimization-trials">Trials</Label>
              <Input
                id="optimization-trials"
                type="number"
                min={1}
                max={500}
                value={nTrials}
                onChange={(event) => setNTrials(Number(event.target.value) || 1)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="optimization-benchmark">Benchmark Symbol</Label>
              <Input
                id="optimization-benchmark"
                value={benchmarkSymbol}
                onChange={(event) => setBenchmarkSymbol(event.target.value.toUpperCase())}
                placeholder="^GSPC"
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-3">
            <div className="space-y-1.5">
              <Label htmlFor="optimization-capital">Initial Capital</Label>
              <Input
                id="optimization-capital"
                type="number"
                min={1}
                value={initialCapital}
                onChange={(event) => setInitialCapital(Number(event.target.value) || 0)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="optimization-commission">Commission</Label>
              <Input
                id="optimization-commission"
                type="number"
                min={0}
                step={0.0001}
                value={commission}
                onChange={(event) => setCommission(Number(event.target.value) || 0)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="optimization-slippage">Slippage</Label>
              <Input
                id="optimization-slippage"
                type="number"
                min={0}
                step={0.0001}
                value={slippage}
                onChange={(event) => setSlippage(Number(event.target.value) || 0)}
              />
            </div>
          </div>

          <div className="flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2">
            <div>
              <p className="text-sm font-medium">Long-only</p>
              <p className="text-xs text-muted-foreground">Apply long-only execution on all optimization trials.</p>
            </div>
            <Switch checked={longOnly} onCheckedChange={setLongOnly} aria-label="Toggle long-only" />
          </div>

          {Object.entries(fixedParameters).length ? (
            <div className="space-y-2 rounded-md border border-border/80 bg-muted/25 p-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Fixed Strategy Parameters</p>
              {Object.entries(fixedParameters).map(([key, value]) => (
                <div key={key} className="flex items-center justify-between gap-3 text-sm">
                  <span className="font-medium">{key}</span>
                  <span className="font-mono text-muted-foreground">{String(value)}</span>
                </div>
              ))}
            </div>
          ) : null}

          <div className="space-y-2">
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Search Space</p>
            <div className="space-y-3">
              {ranges.map((range) => (
                <div key={range.key} className="rounded-md border border-border/80 p-3">
                  <p className="mb-2 text-sm font-medium">{range.label}</p>
                  <div className="grid gap-3 sm:grid-cols-3">
                    <div className="space-y-1">
                      <Label htmlFor={`${range.key}-low`} className="text-xs">
                        Low
                      </Label>
                      <Input
                        id={`${range.key}-low`}
                        type="number"
                        step={range.type === "int" ? 1 : range.step}
                        value={range.low}
                        onChange={(event) =>
                          setRanges((current) =>
                            current.map((item) =>
                              item.key === range.key ? { ...item, low: Number(event.target.value) || 0 } : item,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor={`${range.key}-high`} className="text-xs">
                        High
                      </Label>
                      <Input
                        id={`${range.key}-high`}
                        type="number"
                        step={range.type === "int" ? 1 : range.step}
                        value={range.high}
                        onChange={(event) =>
                          setRanges((current) =>
                            current.map((item) =>
                              item.key === range.key ? { ...item, high: Number(event.target.value) || 0 } : item,
                            ),
                          )
                        }
                      />
                    </div>
                    <div className="space-y-1">
                      <Label htmlFor={`${range.key}-step`} className="text-xs">
                        Step
                      </Label>
                      <Input
                        id={`${range.key}-step`}
                        type="number"
                        min={range.type === "int" ? 1 : 0.0001}
                        step={range.type === "int" ? 1 : 0.0001}
                        value={range.step}
                        onChange={(event) =>
                          setRanges((current) =>
                            current.map((item) =>
                              item.key === range.key ? { ...item, step: Number(event.target.value) || 0 } : item,
                            ),
                          )
                        }
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {validationIssues.length ? (
            <Alert>{validationIssues[0]}</Alert>
          ) : createOptimizationMutation.isError ? (
            <Alert>{getApiErrorMessage(createOptimizationMutation.error)}</Alert>
          ) : null}

          <Button className="w-full" disabled={createOptimizationMutation.isPending || validationIssues.length > 0} onClick={submitOptimization}>
            <Play className="h-4 w-4" />
            {createOptimizationMutation.isPending ? "Submitting..." : "Start Optimization"}
          </Button>
        </CardContent>
      </Card>

      <div className="space-y-6">
        <Card className="panel-hover">
          <CardHeader>
            <div className="flex items-center justify-between gap-3">
              <div>
                <CardTitle>Run Status</CardTitle>
                <CardDescription>Track asynchronous optimization execution and persisted summary.</CardDescription>
              </div>
              {onOpenHistory ? (
                <Button variant="outline" size="sm" onClick={onOpenHistory}>
                  <HistoryIcon className="h-4 w-4" />
                  Open History
                </Button>
              ) : null}
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-md border border-border/80 bg-muted/20 p-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Job Status</p>
              <p className="mt-1">
                <Badge variant={statusVariant(resolvedStatus)}>{resolvedStatus.toUpperCase()}</Badge>
              </p>
            </div>
            <div className="rounded-md border border-border/80 bg-muted/20 p-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Study ID</p>
              <p className="mt-1 truncate font-mono text-xs">{activeRun?.studyId ?? "-"}</p>
            </div>
            <div className="rounded-md border border-border/80 bg-muted/20 p-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Completed Trials</p>
              <p className="mt-1 font-mono text-sm">
                {optimizationSummaryQuery.data?.completed_trials ?? 0} / {optimizationSummaryQuery.data?.n_trials ?? 0}
              </p>
            </div>
            <div className="rounded-md border border-border/80 bg-muted/20 p-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Best Value</p>
              <p className="mt-1 font-mono text-sm">{formatMetric(optimizationSummaryQuery.data?.best_value ?? null)}</p>
            </div>
            {isRunning ? (
              <div className="sm:col-span-2 lg:col-span-4">
                <p className="text-xs text-muted-foreground">
                  Running optimization. Each completed trial is persisted automatically in history as a backtest.
                </p>
              </div>
            ) : null}
          </CardContent>
        </Card>

        {(currentJobStatusQuery.isError || optimizationSummaryQuery.isError || optimizationTrialsQuery.isError) && (
          <Alert>
            {getApiErrorMessage(
              currentJobStatusQuery.error ?? optimizationSummaryQuery.error ?? optimizationTrialsQuery.error,
            )}
          </Alert>
        )}

        <Card className="panel-hover">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-primary" />
              <CardTitle>Optimization Progress</CardTitle>
            </div>
            <CardDescription>Objective value and best-so-far progression per trial number.</CardDescription>
          </CardHeader>
          <CardContent>
            {chartData.length ? (
              <div className="h-[320px] w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 8, right: 16, left: 4, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                    <XAxis dataKey="trial" tickLine={false} axisLine={false} tickMargin={8} />
                    <YAxis tickLine={false} axisLine={false} tickMargin={8} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "0.6rem",
                        border: "1px solid hsl(var(--border))",
                        backgroundColor: "hsl(var(--card))",
                        color: "hsl(var(--card-foreground))",
                      }}
                    />
                    <Line type="monotone" dataKey="value" name="Trial value" stroke="#0ea5e9" dot={false} strokeWidth={2} />
                    <Line type="monotone" dataKey="best" name="Best so far" stroke="hsl(var(--primary))" dot={false} strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
                Start an optimization run to see progress.
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="panel-hover">
          <CardHeader>
            <CardTitle>Trial Results</CardTitle>
            <CardDescription>
              Every completed trial generates one historical backtest entry. Use backtest ID to inspect details.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {optimizationTrialsQuery.data?.trials?.length ? (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Trial</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="text-right">Objective</TableHead>
                    <TableHead className="text-right">Backtest ID</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {optimizationTrialsQuery.data.trials.map((trial) => (
                    <TableRow key={trial.number}>
                      <TableCell className="font-mono text-sm">#{trial.number}</TableCell>
                      <TableCell>
                        <Badge variant={statusVariant(trial.state)}>{trial.state.toUpperCase()}</Badge>
                      </TableCell>
                      <TableCell className="text-right font-mono">{formatMetric(trial.value)}</TableCell>
                      <TableCell className="text-right font-mono">{trial.backtest_id ?? "-"}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            ) : (
              <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
                No trials available yet.
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
