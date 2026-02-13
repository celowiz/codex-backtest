import { zodResolver } from "@hookform/resolvers/zod";
import { Play, Settings2 } from "lucide-react";
import { Controller, useForm } from "react-hook-form";
import { useEffect } from "react";
import { z } from "zod";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MultiSelect } from "@/components/ui/multi-select";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { formatCurrency } from "@/lib/format";
import type { BacktestRequest } from "@/types/backtest";
import type { StrategyTemplate, StrategyType } from "@/types/strategy";

function toDateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

const maTypes = ["sma", "ema", "weighted_ewma"] as const;

const formSchema = z
  .object({
    symbol: z
      .string()
      .trim()
      .min(1, "Symbol is required")
      .max(20, "Symbol is too long")
      .regex(/^[A-Za-z0-9.\-^]+$/, "Use letters, numbers, dot, dash or caret"),
    strategy: z.enum(["rsi", "price_vs_ma", "ma_crossover", "didi_needle", "macd", "bollinger_bands"]),
    period: z.coerce.number().int().min(2).max(300),
    oversold: z.coerce.number().min(1).max(99),
    overbought: z.coerce.number().min(1).max(99),
    fastPeriod: z.coerce.number().int().min(2).max(200),
    slowPeriod: z.coerce.number().int().min(3).max(400),
    shortPeriod: z.coerce.number().int().min(2).max(120),
    basePeriod: z.coerce.number().int().min(3).max(200),
    longPeriod: z.coerce.number().int().min(4).max(400),
    signalPeriod: z.coerce.number().int().min(2).max(100),
    stdDevMultiplier: z.coerce.number().min(0.1).max(5),
    maType: z.enum(maTypes),
    initialCapital: z.coerce.number().positive("Capital must be positive"),
    commission: z.coerce.number().min(0, "Cannot be negative").max(0.25, "Too high"),
    slippage: z.coerce.number().min(0, "Cannot be negative").max(0.25, "Too high"),
    longOnly: z.boolean(),
    benchmarkSymbols: z.array(z.string()).optional(),
    startDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Invalid start date"),
    endDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Invalid end date"),
  })
  .superRefine((values, context) => {
    if (values.strategy === "rsi" && values.oversold >= values.overbought) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Oversold must be below overbought",
        path: ["oversold"],
      });
    }
    if (values.strategy === "ma_crossover" && values.fastPeriod >= values.slowPeriod) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Fast period must be below slow period",
        path: ["fastPeriod"],
      });
    }
    if (values.strategy === "didi_needle") {
      if (values.shortPeriod >= values.basePeriod) {
        context.addIssue({
          code: z.ZodIssueCode.custom,
          message: "Short period must be below base period",
          path: ["shortPeriod"],
        });
      }
      if (values.basePeriod >= values.longPeriod) {
        context.addIssue({
          code: z.ZodIssueCode.custom,
          message: "Base period must be below long period",
          path: ["basePeriod"],
        });
      }
    }
    if (values.strategy === "macd" && values.fastPeriod >= values.slowPeriod) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Fast period must be below slow period",
        path: ["fastPeriod"],
      });
    }
    if (values.startDate > values.endDate) {
      context.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Start date must be before or equal to end date",
        path: ["endDate"],
      });
    }
  });

type BacktestFormValues = z.infer<typeof formSchema>;

const defaultFormValues: BacktestFormValues = {
  symbol: "AAPL",
  strategy: "rsi",
  period: 14,
  oversold: 30,
  overbought: 70,
  fastPeriod: 10,
  slowPeriod: 30,
  shortPeriod: 3,
  basePeriod: 8,
  longPeriod: 20,
  signalPeriod: 9,
  stdDevMultiplier: 2,
  maType: "sma",
  initialCapital: 100000,
  commission: 0.001,
  slippage: 0.0005,
  longOnly: true,
  benchmarkSymbols: [],
  startDate: "",
  endDate: "",
};

function buildDateRange(lookbackYears: number) {
  const endDate = new Date();
  const startDate = new Date();
  startDate.setFullYear(startDate.getFullYear() - lookbackYears);
  return {
    startDate: toDateInputValue(startDate),
    endDate: toDateInputValue(endDate),
  };
}

interface BacktestConfigurationCardProps {
  isSubmitting: boolean;
  errorMessage?: string;
  onSubmit: (payload: BacktestRequest) => void;
  defaults?: Partial<BacktestFormValues> & { lookbackYears?: number };
  selectedTemplate?: StrategyTemplate | null;
}

const benchmarkOptions = [
  { label: "CDI (Brasil)", value: "CDI" },
  { label: "Ibovespa (^BVSP)", value: "^BVSP" },
  { label: "S&P 500 (^GSPC)", value: "^GSPC" },
];

const strategyOptions: { value: StrategyType; label: string }[] = [
  { value: "rsi", label: "RSI Mean Reversion" },
  { value: "price_vs_ma", label: "Price vs Moving Average" },
  { value: "ma_crossover", label: "Moving Average Crossover" },
  { value: "didi_needle", label: "Didi Needle" },
  { value: "macd", label: "MACD Crossover" },
  { value: "bollinger_bands", label: "Bollinger Bands Mean Reversion" },
];

type DashboardStrategy = Exclude<StrategyType, "rule_blocks">;

function isDashboardStrategy(value: StrategyType): value is DashboardStrategy {
  return value !== "rule_blocks";
}

export function BacktestConfigurationCard({
  isSubmitting,
  errorMessage,
  onSubmit,
  defaults,
  selectedTemplate,
}: BacktestConfigurationCardProps) {
  const lookbackYears = defaults?.lookbackYears ?? 2;
  const dateRange = buildDateRange(lookbackYears);
  const mergedDefaults: BacktestFormValues = {
    ...defaultFormValues,
    ...dateRange,
    ...defaults,
  };

  const {
    register,
    handleSubmit,
    formState: { errors },
    control,
    setValue,
    reset,
    watch,
  } = useForm<BacktestFormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: mergedDefaults,
  });

  const selectedStrategy = watch("strategy");
  const currentInitialCapital = watch("initialCapital");
  const initialCapitalAmount = Number(currentInitialCapital);

  useEffect(() => {
    reset(mergedDefaults);
  }, [
    reset,
    defaults?.symbol,
    defaults?.benchmarkSymbols,
    defaults?.lookbackYears,
    defaults?.period,
    defaults?.oversold,
    defaults?.overbought,
    defaults?.initialCapital,
    defaults?.commission,
    defaults?.slippage,
    defaults?.longOnly,
  ]);

  useEffect(() => {
    if (!selectedTemplate) {
      return;
    }
    if (!isDashboardStrategy(selectedTemplate.strategy)) {
      return;
    }

    setValue("strategy", selectedTemplate.strategy, { shouldValidate: true });
    if (selectedTemplate.parameters.period !== undefined) {
      setValue("period", Number(selectedTemplate.parameters.period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.oversold !== undefined) {
      setValue("oversold", Number(selectedTemplate.parameters.oversold), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.overbought !== undefined) {
      setValue("overbought", Number(selectedTemplate.parameters.overbought), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.fast_period !== undefined) {
      setValue("fastPeriod", Number(selectedTemplate.parameters.fast_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.slow_period !== undefined) {
      setValue("slowPeriod", Number(selectedTemplate.parameters.slow_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.ma_type !== undefined) {
      setValue("maType", String(selectedTemplate.parameters.ma_type) as (typeof maTypes)[number], {
        shouldValidate: true,
      });
    }
    if (selectedTemplate.parameters.long_only !== undefined) {
      setValue("longOnly", Boolean(selectedTemplate.parameters.long_only), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.short_period !== undefined) {
      setValue("shortPeriod", Number(selectedTemplate.parameters.short_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.base_period !== undefined) {
      setValue("basePeriod", Number(selectedTemplate.parameters.base_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.long_period !== undefined) {
      setValue("longPeriod", Number(selectedTemplate.parameters.long_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.signal_period !== undefined) {
      setValue("signalPeriod", Number(selectedTemplate.parameters.signal_period), { shouldValidate: true });
    }
    if (selectedTemplate.parameters.std_dev_multiplier !== undefined) {
      setValue("stdDevMultiplier", Number(selectedTemplate.parameters.std_dev_multiplier), { shouldValidate: true });
    }
  }, [selectedTemplate?.id, setValue]);

  const submitHandler = (values: BacktestFormValues) => {
    const normalizedBenchmarks = (values.benchmarkSymbols ?? [])
      .map((symbol) => symbol.trim().toUpperCase())
      .filter(Boolean);

    let parameters: Record<string, unknown>;
    switch (values.strategy) {
      case "rsi":
        parameters = {
          period: values.period,
          oversold: values.oversold,
          overbought: values.overbought,
          long_only: values.longOnly,
        };
        break;
      case "price_vs_ma":
        parameters = {
          period: values.period,
          ma_type: values.maType,
          long_only: values.longOnly,
        };
        break;
      case "ma_crossover":
        parameters = {
          fast_period: values.fastPeriod,
          slow_period: values.slowPeriod,
          ma_type: values.maType,
          long_only: values.longOnly,
        };
        break;
      case "didi_needle":
        parameters = {
          short_period: values.shortPeriod,
          base_period: values.basePeriod,
          long_period: values.longPeriod,
          ma_type: values.maType,
          long_only: values.longOnly,
        };
        break;
      case "macd":
        parameters = {
          fast_period: values.fastPeriod,
          slow_period: values.slowPeriod,
          signal_period: values.signalPeriod,
          long_only: values.longOnly,
        };
        break;
      case "bollinger_bands":
        parameters = {
          period: values.period,
          std_dev_multiplier: values.stdDevMultiplier,
          ma_type: values.maType,
          long_only: values.longOnly,
        };
        break;
      default:
        parameters = {};
    }

    onSubmit({
      symbol: values.symbol.trim().toUpperCase(),
      strategy: values.strategy,
      parameters,
      long_only: values.longOnly,
      initial_capital: values.initialCapital,
      commission: values.commission,
      slippage: values.slippage,
      benchmark_symbol: normalizedBenchmarks[0] || undefined,
      start_date: values.startDate,
      end_date: values.endDate,
    });
  };

  return (
    <Card className="panel-hover h-full">
      <CardHeader>
        <div className="flex items-center gap-2">
          <Settings2 className="h-4 w-4 text-primary" />
          <CardTitle>Backtest Configuration</CardTitle>
        </div>
        <CardDescription>Configure symbol, strategy settings, and execution assumptions.</CardDescription>
      </CardHeader>
      <CardContent>
        <form className="space-y-4" onSubmit={handleSubmit(submitHandler)}>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="symbol">Symbol</Label>
              <Input
                id="symbol"
                placeholder="AAPL"
                {...register("symbol")}
                onBlur={(event) => setValue("symbol", event.target.value.toUpperCase().trim(), { shouldValidate: true })}
              />
              {errors.symbol ? <p className="text-xs text-destructive">{errors.symbol.message}</p> : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="strategy">Strategy</Label>
              <Select id="strategy" {...register("strategy")}>
                {strategyOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </Select>
            </div>
          </div>

          {selectedStrategy === "rsi" ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="period">RSI Period</Label>
                <Input id="period" type="number" {...register("period")} />
                {errors.period ? <p className="text-xs text-destructive">{errors.period.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="oversold">Oversold</Label>
                <Input id="oversold" type="number" {...register("oversold")} />
                {errors.oversold ? <p className="text-xs text-destructive">{errors.oversold.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="overbought">Overbought</Label>
                <Input id="overbought" type="number" {...register("overbought")} />
                {errors.overbought ? <p className="text-xs text-destructive">{errors.overbought.message}</p> : null}
              </div>
            </div>
          ) : null}

          {selectedStrategy === "price_vs_ma" ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor="period">MA Period</Label>
                <Input id="period" type="number" {...register("period")} />
                {errors.period ? <p className="text-xs text-destructive">{errors.period.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="maType">MA Type</Label>
                <Select id="maType" {...register("maType")}>
                  <option value="sma">Simple (SMA)</option>
                  <option value="ema">Exponential (EMA)</option>
                  <option value="weighted_ewma">Weighted EWMA (WMA)</option>
                </Select>
              </div>
            </div>
          ) : null}

          {selectedStrategy === "ma_crossover" ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="fastPeriod">Fast Period</Label>
                <Input id="fastPeriod" type="number" {...register("fastPeriod")} />
                {errors.fastPeriod ? <p className="text-xs text-destructive">{errors.fastPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="slowPeriod">Slow Period</Label>
                <Input id="slowPeriod" type="number" {...register("slowPeriod")} />
                {errors.slowPeriod ? <p className="text-xs text-destructive">{errors.slowPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="maType">MA Type</Label>
                <Select id="maType" {...register("maType")}>
                  <option value="sma">Simple (SMA)</option>
                  <option value="ema">Exponential (EMA)</option>
                  <option value="weighted_ewma">Weighted EWMA (WMA)</option>
                </Select>
              </div>
            </div>
          ) : null}

          {selectedStrategy === "didi_needle" ? (
            <div className="grid gap-4 sm:grid-cols-4">
              <div className="space-y-1.5">
                <Label htmlFor="shortPeriod">Short Period</Label>
                <Input id="shortPeriod" type="number" {...register("shortPeriod")} />
                {errors.shortPeriod ? <p className="text-xs text-destructive">{errors.shortPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="basePeriod">Base Period</Label>
                <Input id="basePeriod" type="number" {...register("basePeriod")} />
                {errors.basePeriod ? <p className="text-xs text-destructive">{errors.basePeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="longPeriod">Long Period</Label>
                <Input id="longPeriod" type="number" {...register("longPeriod")} />
                {errors.longPeriod ? <p className="text-xs text-destructive">{errors.longPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="maType">MA Type</Label>
                <Select id="maType" {...register("maType")}>
                  <option value="sma">Simple (SMA)</option>
                  <option value="ema">Exponential (EMA)</option>
                  <option value="weighted_ewma">Weighted EWMA (WMA)</option>
                </Select>
              </div>
            </div>
          ) : null}

          {selectedStrategy === "macd" ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="fastPeriod">Fast EMA Period</Label>
                <Input id="fastPeriod" type="number" {...register("fastPeriod")} />
                {errors.fastPeriod ? <p className="text-xs text-destructive">{errors.fastPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="slowPeriod">Slow EMA Period</Label>
                <Input id="slowPeriod" type="number" {...register("slowPeriod")} />
                {errors.slowPeriod ? <p className="text-xs text-destructive">{errors.slowPeriod.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="signalPeriod">Signal EMA Period</Label>
                <Input id="signalPeriod" type="number" {...register("signalPeriod")} />
                {errors.signalPeriod ? <p className="text-xs text-destructive">{errors.signalPeriod.message}</p> : null}
              </div>
            </div>
          ) : null}

          {selectedStrategy === "bollinger_bands" ? (
            <div className="grid gap-4 sm:grid-cols-3">
              <div className="space-y-1.5">
                <Label htmlFor="period">Band Period</Label>
                <Input id="period" type="number" {...register("period")} />
                {errors.period ? <p className="text-xs text-destructive">{errors.period.message}</p> : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="stdDevMultiplier">Std Dev Multiplier</Label>
                <Input id="stdDevMultiplier" type="number" step="0.1" {...register("stdDevMultiplier")} />
                {errors.stdDevMultiplier ? (
                  <p className="text-xs text-destructive">{errors.stdDevMultiplier.message}</p>
                ) : null}
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="maType">Midline MA Type</Label>
                <Select id="maType" {...register("maType")}>
                  <option value="sma">Simple (SMA)</option>
                  <option value="ema">Exponential (EMA)</option>
                  <option value="weighted_ewma">Weighted EWMA (WMA)</option>
                </Select>
              </div>
            </div>
          ) : null}

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="initialCapital">Initial Capital</Label>
              <Input
                id="initialCapital"
                type="number"
                className="[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
                {...register("initialCapital", { valueAsNumber: true })}
              />
              <p className="text-xs text-muted-foreground">
                {formatCurrency(Number.isFinite(initialCapitalAmount) ? initialCapitalAmount : 0)}
              </p>
              {errors.initialCapital ? <p className="text-xs text-destructive">{errors.initialCapital.message}</p> : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="benchmarkSymbols">Benchmark</Label>
              <Controller
                name="benchmarkSymbols"
                control={control}
                render={({ field }) => (
                  <MultiSelect
                    id="benchmarkSymbols"
                    options={benchmarkOptions}
                    value={field.value ?? []}
                    onChange={field.onChange}
                    placeholder="Select one benchmark"
                  />
                )}
              />
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="startDate">Start Date</Label>
              <Input id="startDate" type="date" {...register("startDate")} />
              {errors.startDate ? <p className="text-xs text-destructive">{errors.startDate.message}</p> : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="endDate">End Date</Label>
              <Input id="endDate" type="date" {...register("endDate")} />
              {errors.endDate ? <p className="text-xs text-destructive">{errors.endDate.message}</p> : null}
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="commission">Commission</Label>
              <Input id="commission" type="number" step="0.0001" {...register("commission")} />
              {errors.commission ? <p className="text-xs text-destructive">{errors.commission.message}</p> : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="slippage">Slippage</Label>
              <Input id="slippage" type="number" step="0.0001" {...register("slippage")} />
              {errors.slippage ? <p className="text-xs text-destructive">{errors.slippage.message}</p> : null}
            </div>
          </div>

          <div className="flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2">
            <div>
              <p className="text-sm font-medium">Long-only mode</p>
              <p className="text-xs text-muted-foreground">Disable short exposure during signal execution.</p>
            </div>
            <Controller
              name="longOnly"
              control={control}
              render={({ field }) => (
                <Switch checked={field.value} onCheckedChange={field.onChange} aria-label="Toggle long-only mode" />
              )}
            />
          </div>

          {errorMessage ? <Alert>{errorMessage}</Alert> : null}

          <Button className="w-full" type="submit" disabled={isSubmitting}>
            <Play className="h-4 w-4" />
            {isSubmitting ? "Running Backtest..." : "Run Backtest"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
