import { type DragEvent, type ReactNode, useMemo, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Braces, GitBranch, Play, Trash2 } from "lucide-react";

import { DownloadTearsheetButton } from "@/components/backtest/DownloadTearsheetButton";
import { EquityCurveChartCard } from "@/components/backtest/EquityCurveChartCard";
import { MetricsGrid } from "@/components/backtest/MetricsGrid";
import { StrategyDiagnosticsChartCard } from "@/components/backtest/StrategyDiagnosticsChartCard";
import { TradesTableCard } from "@/components/backtest/TradesTableCard";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MultiSelect } from "@/components/ui/multi-select";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { formatCurrency } from "@/lib/format";
import { getApiErrorMessage, runBacktest } from "@/lib/api";
import type { BacktestRequest, BacktestResponse } from "@/types/backtest";
import type {
  IndicatorName,
  RuleComparator,
  RuleConditionNode,
  RuleGroupNode,
  RuleNode,
  RuleOperand,
  SerializableRuleNode,
} from "@/types/rule-blocks";

const DRAG_MIME = "application/x-qra-rule-block";

interface SignalBlocksPageProps {
  defaults?: {
    symbol: string;
    benchmarkSymbols: string[];
    lookbackYears: number;
    longOnly: boolean;
    initialCapital: number;
    commission: number;
    slippage: number;
  };
}

type IndicatorParam = {
  key: string;
  label: string;
  type: "number" | "select";
  min?: number;
  max?: number;
  step?: number;
  defaultValue: number | string;
  options?: Array<{ value: string; label: string }>;
};

const indicatorCatalog: Record<
  IndicatorName,
  {
    label: string;
    params: IndicatorParam[];
  }
> = {
  rsi: {
    label: "RSI",
    params: [{ key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 14 }],
  },
  sma: {
    label: "SMA",
    params: [{ key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 20 }],
  },
  ema: {
    label: "EMA",
    params: [{ key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 20 }],
  },
  weighted_ewma: {
    label: "Weighted EWMA",
    params: [{ key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 20 }],
  },
  macd_line: {
    label: "MACD Line",
    params: [
      { key: "fast_period", label: "Fast", type: "number", min: 2, max: 100, step: 1, defaultValue: 12 },
      { key: "slow_period", label: "Slow", type: "number", min: 3, max: 200, step: 1, defaultValue: 26 },
      { key: "signal_period", label: "Signal", type: "number", min: 2, max: 100, step: 1, defaultValue: 9 },
    ],
  },
  macd_signal: {
    label: "MACD Signal",
    params: [
      { key: "fast_period", label: "Fast", type: "number", min: 2, max: 100, step: 1, defaultValue: 12 },
      { key: "slow_period", label: "Slow", type: "number", min: 3, max: 200, step: 1, defaultValue: 26 },
      { key: "signal_period", label: "Signal", type: "number", min: 2, max: 100, step: 1, defaultValue: 9 },
    ],
  },
  macd_hist: {
    label: "MACD Histogram",
    params: [
      { key: "fast_period", label: "Fast", type: "number", min: 2, max: 100, step: 1, defaultValue: 12 },
      { key: "slow_period", label: "Slow", type: "number", min: 3, max: 200, step: 1, defaultValue: 26 },
      { key: "signal_period", label: "Signal", type: "number", min: 2, max: 100, step: 1, defaultValue: 9 },
    ],
  },
  bollinger_upper: {
    label: "Bollinger Upper",
    params: [
      { key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 20 },
      { key: "std_dev_multiplier", label: "StdDev", type: "number", min: 0.1, max: 5, step: 0.1, defaultValue: 2 },
      {
        key: "ma_type",
        label: "MA",
        type: "select",
        defaultValue: "sma",
        options: [
          { value: "sma", label: "SMA" },
          { value: "ema", label: "EMA" },
          { value: "weighted_ewma", label: "Weighted EWMA" },
        ],
      },
    ],
  },
  bollinger_lower: {
    label: "Bollinger Lower",
    params: [
      { key: "period", label: "Period", type: "number", min: 2, max: 300, step: 1, defaultValue: 20 },
      { key: "std_dev_multiplier", label: "StdDev", type: "number", min: 0.1, max: 5, step: 0.1, defaultValue: 2 },
      {
        key: "ma_type",
        label: "MA",
        type: "select",
        defaultValue: "sma",
        options: [
          { value: "sma", label: "SMA" },
          { value: "ema", label: "EMA" },
          { value: "weighted_ewma", label: "Weighted EWMA" },
        ],
      },
    ],
  },
};

const comparatorOptions: RuleComparator[] = [">", ">=", "<", "<=", "==", "!="];

const benchmarkOptions = [
  { label: "CDI (Brasil)", value: "CDI" },
  { label: "Ibovespa (^BVSP)", value: "^BVSP" },
  { label: "S&P 500 (^GSPC)", value: "^GSPC" },
];

function toDateInputValue(value: Date): string {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function buildDateRange(lookbackYears: number) {
  const endDate = new Date();
  const startDate = new Date();
  startDate.setFullYear(startDate.getFullYear() - lookbackYears);
  return {
    startDate: toDateInputValue(startDate),
    endDate: toDateInputValue(endDate),
  };
}

function makeId(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `node_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
}

function defaultIndicatorParams(name: IndicatorName): Record<string, number | string> {
  const def = indicatorCatalog[name];
  const params: Record<string, number | string> = {};
  for (const param of def.params) {
    params[param.key] = param.defaultValue;
  }
  return params;
}

function defaultIndicatorOperand(name: IndicatorName): RuleOperand {
  return {
    type: "indicator",
    indicator: name,
    params: defaultIndicatorParams(name),
  };
}

function createConditionNode(): RuleConditionNode {
  return {
    id: makeId(),
    type: "condition",
    left: { type: "price", field: "close" },
    comparator: ">",
    right: defaultIndicatorOperand("sma"),
  };
}

function createGroupNode(operator: "AND" | "OR"): RuleGroupNode {
  return {
    id: makeId(),
    type: "group",
    operator,
    children: [createConditionNode()],
  };
}

function appendChildToGroup(root: RuleGroupNode, groupId: string, child: RuleNode): RuleGroupNode {
  if (root.id === groupId) {
    return { ...root, children: [...root.children, child] };
  }
  return {
    ...root,
    children: root.children.map((item) =>
      item.type === "group" ? appendChildToGroup(item, groupId, child) : item,
    ),
  };
}

function updateNode(root: RuleGroupNode, nodeId: string, updater: (node: RuleNode) => RuleNode): RuleGroupNode {
  const nextChildren = root.children.map((child) => {
    if (child.id === nodeId) {
      return updater(child);
    }
    if (child.type === "group") {
      return updateNode(child, nodeId, updater);
    }
    return child;
  });
  return { ...root, children: nextChildren };
}

function removeNode(root: RuleGroupNode, nodeId: string): RuleGroupNode {
  return {
    ...root,
    children: root.children
      .filter((child) => child.id !== nodeId)
      .map((child) => (child.type === "group" ? removeNode(child, nodeId) : child)),
  };
}

function serializeOperand(operand: RuleOperand): RuleOperand {
  if (operand.type !== "indicator") {
    return operand;
  }
  const normalizedParams: Record<string, number | string> = {};
  for (const [key, value] of Object.entries(operand.params)) {
    normalizedParams[key] = typeof value === "number" ? value : Number.isFinite(Number(value)) ? Number(value) : String(value);
  }
  return {
    ...operand,
    params: normalizedParams,
  };
}

function serializeRuleNode(node: RuleNode): SerializableRuleNode {
  if (node.type === "condition") {
    return {
      type: "condition",
      left: serializeOperand(node.left),
      comparator: node.comparator,
      right: serializeOperand(node.right),
    };
  }
  return {
    type: "group",
    operator: node.operator,
    children: node.children.map((child) => serializeRuleNode(child)),
  };
}

function hasEmptyGroup(node: RuleNode): boolean {
  if (node.type === "condition") {
    return false;
  }
  if (node.children.length === 0) {
    return true;
  }
  return node.children.some((child) => hasEmptyGroup(child));
}

function operandSummary(operand: RuleOperand): string {
  if (operand.type === "price") {
    return "Close";
  }
  if (operand.type === "number") {
    return String(operand.value);
  }
  const label = indicatorCatalog[operand.indicator]?.label ?? operand.indicator;
  const params = Object.entries(operand.params)
    .map(([key, value]) => `${key}=${value}`)
    .join(", ");
  return `${label}(${params})`;
}

interface OperandEditorProps {
  operand: RuleOperand;
  onChange: (next: RuleOperand) => void;
}

function OperandEditor({ operand, onChange }: OperandEditorProps) {
  return (
    <div className="space-y-2 rounded-md border border-border/70 bg-muted/20 p-2">
      <div className="grid gap-2 sm:grid-cols-2">
        <div className="space-y-1">
          <Label className="text-xs">Operand Type</Label>
          <Select
            value={operand.type}
            onChange={(event) => {
              const nextType = event.target.value as RuleOperand["type"];
              if (nextType === "price") {
                onChange({ type: "price", field: "close" });
                return;
              }
              if (nextType === "number") {
                onChange({ type: "number", value: 0 });
                return;
              }
              onChange(defaultIndicatorOperand("sma"));
            }}
          >
            <option value="price">Price</option>
            <option value="indicator">Indicator</option>
            <option value="number">Number</option>
          </Select>
        </div>

        {operand.type === "price" ? (
          <div className="space-y-1">
            <Label className="text-xs">Field</Label>
            <Select value="close" disabled>
              <option value="close">Close</option>
            </Select>
          </div>
        ) : null}

        {operand.type === "number" ? (
          <div className="space-y-1">
            <Label className="text-xs">Value</Label>
            <Input
              type="number"
              value={operand.value}
              onChange={(event) => onChange({ type: "number", value: Number(event.target.value) || 0 })}
            />
          </div>
        ) : null}

        {operand.type === "indicator" ? (
          <div className="space-y-1 sm:col-span-2">
            <Label className="text-xs">Indicator</Label>
            <Select
              value={operand.indicator}
              onChange={(event) => {
                const nextIndicator = event.target.value as IndicatorName;
                onChange(defaultIndicatorOperand(nextIndicator));
              }}
            >
              {Object.entries(indicatorCatalog).map(([key, metadata]) => (
                <option key={key} value={key}>
                  {metadata.label}
                </option>
              ))}
            </Select>
          </div>
        ) : null}
      </div>

      {operand.type === "indicator" ? (
        <div className="grid gap-2 sm:grid-cols-3">
          {indicatorCatalog[operand.indicator].params.map((param) => (
            <div key={param.key} className="space-y-1">
              <Label className="text-xs">{param.label}</Label>
              {param.type === "number" ? (
                <Input
                  type="number"
                  min={param.min}
                  max={param.max}
                  step={param.step}
                  value={operand.params[param.key]}
                  onChange={(event) =>
                    onChange({
                      ...operand,
                      params: {
                        ...operand.params,
                        [param.key]: Number(event.target.value),
                      },
                    })
                  }
                />
              ) : (
                <Select
                  value={String(operand.params[param.key])}
                  onChange={(event) =>
                    onChange({
                      ...operand,
                      params: {
                        ...operand.params,
                        [param.key]: event.target.value,
                      },
                    })
                  }
                >
                  {(param.options ?? []).map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              )}
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

interface RuleTreeBuilderProps {
  title: string;
  root: RuleGroupNode;
  onChange: (next: RuleGroupNode) => void;
}

function RuleTreeBuilder({ title, root, onChange }: RuleTreeBuilderProps) {
  const handleDrop = (event: DragEvent<HTMLDivElement>, groupId: string) => {
    event.preventDefault();
    const payload = event.dataTransfer.getData(DRAG_MIME);
    if (!payload) {
      return;
    }

    const template = payload as "condition" | "group_and" | "group_or";
    const nextNode: RuleNode =
      template === "condition"
        ? createConditionNode()
        : createGroupNode(template === "group_and" ? "AND" : "OR");

    onChange(appendChildToGroup(root, groupId, nextNode));
  };

  const renderNode = (node: RuleNode, isRoot = false): ReactNode => {
    if (node.type === "condition") {
      return (
        <Card key={node.id} className="border-border/70 bg-card/70">
          <CardContent className="space-y-3 p-3">
            <div className="flex items-center justify-between gap-3">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Condition Block</p>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={() => onChange(removeNode(root, node.id))}
                aria-label="Remove condition"
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>

            <div className="space-y-2">
              <Label className="text-xs">Left Operand</Label>
              <OperandEditor
                operand={node.left}
                onChange={(nextOperand) =>
                  onChange(
                    updateNode(root, node.id, (current) =>
                      current.type === "condition" ? { ...current, left: nextOperand } : current,
                    ),
                  )
                }
              />
            </div>

            <div className="space-y-1">
              <Label className="text-xs">Comparator</Label>
              <Select
                value={node.comparator}
                onChange={(event) =>
                  onChange(
                    updateNode(root, node.id, (current) =>
                      current.type === "condition"
                        ? { ...current, comparator: event.target.value as RuleComparator }
                        : current,
                    ),
                  )
                }
              >
                {comparatorOptions.map((option) => (
                  <option key={option} value={option}>
                    {option}
                  </option>
                ))}
              </Select>
            </div>

            <div className="space-y-2">
              <Label className="text-xs">Right Operand</Label>
              <OperandEditor
                operand={node.right}
                onChange={(nextOperand) =>
                  onChange(
                    updateNode(root, node.id, (current) =>
                      current.type === "condition" ? { ...current, right: nextOperand } : current,
                    ),
                  )
                }
              />
            </div>
          </CardContent>
        </Card>
      );
    }

    return (
      <Card key={node.id} className="border-primary/30 bg-primary/5">
        <CardHeader className="pb-3">
          <div className="flex items-center justify-between gap-3">
            <div className="space-y-1">
              <p className="text-xs uppercase tracking-wide text-muted-foreground">Logical Group</p>
              <div className="flex items-center gap-2">
                <GitBranch className="h-4 w-4 text-primary" />
                <Select
                  value={node.operator}
                  onChange={(event) =>
                    onChange(
                      updateNode(root, node.id, (current) =>
                        current.type === "group"
                          ? { ...current, operator: event.target.value as RuleGroupNode["operator"] }
                          : current,
                      ),
                    )
                  }
                  className="w-28"
                >
                  <option value="AND">AND</option>
                  <option value="OR">OR</option>
                </Select>
              </div>
            </div>
            {!isRoot ? (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={() => onChange(removeNode(root, node.id))}
                aria-label="Remove group"
              >
                <Trash2 className="h-4 w-4" />
              </Button>
            ) : null}
          </div>
          <CardDescription>
            {node.children.length
              ? `This group has ${node.children.length} child block(s).`
              : "Drag blocks from the palette into this group."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div
            className="rounded-md border border-dashed border-primary/50 bg-background/70 px-3 py-2 text-sm text-muted-foreground"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => handleDrop(event, node.id)}
          >
            Drop blocks here
          </div>

          <div className="space-y-3">{node.children.map((child) => renderNode(child))}</div>
        </CardContent>
      </Card>
    );
  };

  return (
    <div className="space-y-3">
      <h4 className="text-sm font-semibold">{title}</h4>
      {renderNode(root, true)}
    </div>
  );
}

export function SignalBlocksPage({ defaults }: SignalBlocksPageProps) {
  const lookbackYears = defaults?.lookbackYears ?? 2;
  const dateRange = buildDateRange(lookbackYears);

  const [symbol, setSymbol] = useState(defaults?.symbol ?? "AAPL");
  const [benchmarkSymbols, setBenchmarkSymbols] = useState<string[]>(defaults?.benchmarkSymbols ?? []);
  const [startDate, setStartDate] = useState(dateRange.startDate);
  const [endDate, setEndDate] = useState(dateRange.endDate);
  const [longOnly, setLongOnly] = useState(defaults?.longOnly ?? true);
  const [initialCapital, setInitialCapital] = useState(defaults?.initialCapital ?? 100000);
  const [commission, setCommission] = useState(defaults?.commission ?? 0.001);
  const [slippage, setSlippage] = useState(defaults?.slippage ?? 0.0005);

  const [entryRule, setEntryRule] = useState<RuleGroupNode>(() => createGroupNode("AND"));
  const [exitRule, setExitRule] = useState<RuleGroupNode>(() => createGroupNode("OR"));

  const [result, setResult] = useState<BacktestResponse | null>(null);

  const runBacktestMutation = useMutation({
    mutationFn: (payload: BacktestRequest) => runBacktest(payload),
    onSuccess: (response) => {
      setResult(response);
    },
  });

  const validationError = useMemo(() => {
    if (!symbol.trim()) {
      return "Symbol is required.";
    }
    if (!startDate || !endDate) {
      return "Start and end dates are required.";
    }
    if (startDate > endDate) {
      return "Start date must be before or equal to end date.";
    }
    if (!Number.isFinite(initialCapital) || initialCapital <= 0) {
      return "Initial capital must be greater than zero.";
    }
    if (!Number.isFinite(commission) || commission < 0) {
      return "Commission cannot be negative.";
    }
    if (!Number.isFinite(slippage) || slippage < 0) {
      return "Slippage cannot be negative.";
    }
    if (hasEmptyGroup(entryRule) || hasEmptyGroup(exitRule)) {
      return "Every logical group must contain at least one child block.";
    }
    return null;
  }, [commission, endDate, entryRule, exitRule, initialCapital, slippage, startDate, symbol]);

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

  const handleRunBacktest = () => {
    if (validationError) {
      return;
    }
    const payload: BacktestRequest = {
      symbol: symbol.trim().toUpperCase(),
      strategy: "rule_blocks",
      parameters: {
        entry_rule: serializeRuleNode(entryRule),
        exit_rule: serializeRuleNode(exitRule),
        long_only: longOnly,
      },
      long_only: longOnly,
      initial_capital: initialCapital,
      commission,
      slippage,
      benchmark_symbol: benchmarkSymbols[0] || undefined,
      benchmark_symbols: benchmarkSymbols.length ? benchmarkSymbols : undefined,
      start_date: startDate,
      end_date: endDate,
    };
    runBacktestMutation.mutate(payload);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs uppercase tracking-[0.25em] text-muted-foreground">Rule Composer</p>
          <h3 className="mt-2 flex items-center gap-2 text-2xl font-semibold">
            <Braces className="h-6 w-6 text-primary" />
            Signal Blocks Lab
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">
            Build entry/exit logic with drag-and-drop blocks and run backtests immediately.
          </p>
        </div>
        <DownloadTearsheetButton backtestId={result?.backtest_id ?? null} />
      </div>

      <section className="grid grid-cols-12 gap-6">
        <div className="col-span-12 xl:col-span-5 space-y-6">
          <Card className="panel-hover">
            <CardHeader>
              <CardTitle>Execution Settings</CardTitle>
              <CardDescription>Configure symbol, period, execution assumptions and benchmark references.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-symbol">Symbol</Label>
                  <Input
                    id="signal-block-symbol"
                    value={symbol}
                    onChange={(event) => setSymbol(event.target.value.toUpperCase())}
                    placeholder="AAPL"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-benchmarks">Benchmarks</Label>
                  <MultiSelect
                    id="signal-block-benchmarks"
                    options={benchmarkOptions}
                    value={benchmarkSymbols}
                    onChange={setBenchmarkSymbols}
                    placeholder="Select benchmarks"
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-start">Start Date</Label>
                  <Input id="signal-block-start" type="date" value={startDate} onChange={(event) => setStartDate(event.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-end">End Date</Label>
                  <Input id="signal-block-end" type="date" value={endDate} onChange={(event) => setEndDate(event.target.value)} />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-capital">Initial Capital</Label>
                  <Input
                    id="signal-block-capital"
                    type="number"
                    value={initialCapital}
                    onChange={(event) => setInitialCapital(Number(event.target.value) || 0)}
                  />
                  <p className="text-xs text-muted-foreground">{formatCurrency(initialCapital)}</p>
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-commission">Commission</Label>
                  <Input
                    id="signal-block-commission"
                    type="number"
                    step={0.0001}
                    min={0}
                    value={commission}
                    onChange={(event) => setCommission(Number(event.target.value) || 0)}
                  />
                </div>
                <div className="space-y-1.5">
                  <Label htmlFor="signal-block-slippage">Slippage</Label>
                  <Input
                    id="signal-block-slippage"
                    type="number"
                    step={0.0001}
                    min={0}
                    value={slippage}
                    onChange={(event) => setSlippage(Number(event.target.value) || 0)}
                  />
                </div>
              </div>

              <div className="flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2">
                <div>
                  <p className="text-sm font-medium">Long-only</p>
                  <p className="text-xs text-muted-foreground">If disabled, exit events can switch to short positions.</p>
                </div>
                <Switch checked={longOnly} onCheckedChange={setLongOnly} />
              </div>
            </CardContent>
          </Card>

          <Card className="panel-hover">
            <CardHeader>
              <CardTitle>Block Palette</CardTitle>
              <CardDescription>Drag these blocks into Entry or Exit rule groups.</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 sm:grid-cols-3">
              <button
                type="button"
                className="rounded-md border border-border/80 bg-background px-3 py-2 text-left text-sm hover:bg-muted/40"
                draggable
                onDragStart={(event) => {
                  event.dataTransfer.setData(DRAG_MIME, "condition");
                }}
              >
                <p className="font-medium">Condition</p>
                <p className="text-xs text-muted-foreground">Comparison block</p>
              </button>
              <button
                type="button"
                className="rounded-md border border-border/80 bg-background px-3 py-2 text-left text-sm hover:bg-muted/40"
                draggable
                onDragStart={(event) => {
                  event.dataTransfer.setData(DRAG_MIME, "group_and");
                }}
              >
                <p className="font-medium">AND Group</p>
                <p className="text-xs text-muted-foreground">All children true</p>
              </button>
              <button
                type="button"
                className="rounded-md border border-border/80 bg-background px-3 py-2 text-left text-sm hover:bg-muted/40"
                draggable
                onDragStart={(event) => {
                  event.dataTransfer.setData(DRAG_MIME, "group_or");
                }}
              >
                <p className="font-medium">OR Group</p>
                <p className="text-xs text-muted-foreground">Any child true</p>
              </button>
            </CardContent>
          </Card>

          <RuleTreeBuilder title="Entry Rule (Open / Stay Long)" root={entryRule} onChange={setEntryRule} />
          <RuleTreeBuilder title="Exit Rule (Close / Flip)" root={exitRule} onChange={setExitRule} />

          <Card className="panel-hover">
            <CardHeader>
              <CardTitle>Run Strategy</CardTitle>
              <CardDescription>
                Entry summary: {entryRule.children.map((item) => (item.type === "condition" ? operandSummary(item.left) : "Group")).join(" | ") || "No blocks"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              {validationError ? <Alert>{validationError}</Alert> : null}
              {runBacktestMutation.isError ? <Alert>{getApiErrorMessage(runBacktestMutation.error)}</Alert> : null}
              <Button type="button" className="w-full" onClick={handleRunBacktest} disabled={runBacktestMutation.isPending || Boolean(validationError)}>
                <Play className="h-4 w-4" />
                {runBacktestMutation.isPending ? "Running..." : "Run Block Strategy Backtest"}
              </Button>
            </CardContent>
          </Card>
        </div>

        <div className="col-span-12 xl:col-span-7 space-y-6">
          <EquityCurveChartCard
            equityCurve={equityCurve}
            buyAndHold={buyAndHold}
            benchmarks={benchmarks}
            isLoading={runBacktestMutation.isPending}
          />
          <StrategyDiagnosticsChartCard
            candles={candles}
            indicator={indicator}
            indicators={indicators}
            equityCurve={equityCurve}
            signals={signals}
            shares={shares}
            isLoading={runBacktestMutation.isPending}
          />
          <MetricsGrid metrics={metrics} isLoading={runBacktestMutation.isPending} />
          <TradesTableCard trades={trades} isLoading={runBacktestMutation.isPending} />
        </div>
      </section>
    </div>
  );
}
