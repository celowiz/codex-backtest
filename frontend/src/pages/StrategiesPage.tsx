import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Save, Trash2 } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import {
  createStrategyTemplate,
  deleteStrategyTemplate,
  getApiErrorMessage,
  getStrategyCatalog,
  listStrategyTemplates,
  updateStrategyTemplate,
} from "@/lib/api";
import type {
  StrategyDefinition,
  StrategyTemplate,
  StrategyTemplatePayload,
  StrategyType,
} from "@/types/strategy";

interface StrategiesPageProps {
  onUseTemplate: (template: StrategyTemplate) => void;
}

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

function buildDefaultPayload(strategy: StrategyType, definitions: StrategyDefinition[]): StrategyTemplatePayload {
  const definition = definitions.find((item) => item.key === strategy) ?? definitions[0] ?? fallbackDefinitions[0];
  const parameters: Record<string, unknown> = {};
  for (const parameter of definition.parameters) {
    parameters[parameter.key] = parameter.default;
  }
  return {
    name: "",
    description: "",
    strategy: definition.key,
    parameters,
  };
}

function parseNumericInput(value: string, type: "int" | "float"): number {
  const parsed = Number(value);
  if (!Number.isFinite(parsed)) {
    return 0;
  }
  return type === "int" ? Math.trunc(parsed) : parsed;
}

function summarizeParameters(parameters: Record<string, unknown>): string {
  const entries = Object.entries(parameters);
  if (!entries.length) {
    return "No parameters";
  }
  return entries
    .slice(0, 4)
    .map(([key, value]) => `${key}=${String(value)}`)
    .join(" | ");
}

export function StrategiesPage({ onUseTemplate }: StrategiesPageProps) {
  const queryClient = useQueryClient();

  const catalogQuery = useQuery({
    queryKey: ["strategy-catalog"],
    queryFn: getStrategyCatalog,
  });

  const definitions = catalogQuery.data?.definitions?.length ? catalogQuery.data.definitions : fallbackDefinitions;

  const [editingTemplateId, setEditingTemplateId] = useState<number | null>(null);
  const [payload, setPayload] = useState<StrategyTemplatePayload>(() => buildDefaultPayload("rsi", definitions));

  const templatesQuery = useQuery({
    queryKey: ["strategy-templates"],
    queryFn: listStrategyTemplates,
  });

  const currentDefinition = useMemo(
    () => definitions.find((item) => item.key === payload.strategy) ?? definitions[0] ?? fallbackDefinitions[0],
    [definitions, payload.strategy],
  );

  const saveMutation = useMutation({
    mutationFn: async (nextPayload: StrategyTemplatePayload) => {
      if (editingTemplateId) {
        return updateStrategyTemplate(editingTemplateId, nextPayload);
      }
      return createStrategyTemplate(nextPayload);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategy-templates"] });
      setEditingTemplateId(null);
      setPayload(buildDefaultPayload(payload.strategy, definitions));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteStrategyTemplate,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["strategy-templates"] });
      if (editingTemplateId) {
        setEditingTemplateId(null);
        setPayload(buildDefaultPayload(payload.strategy, definitions));
      }
    },
  });

  const canSave = useMemo(() => {
    if (!payload.name.trim()) {
      return false;
    }

    for (const parameter of currentDefinition.parameters) {
      const value = payload.parameters[parameter.key];
      if (parameter.required && (value === undefined || value === null || value === "")) {
        return false;
      }
      if ((parameter.type === "int" || parameter.type === "float") && value !== undefined) {
        const numeric = Number(value);
        if (!Number.isFinite(numeric)) {
          return false;
        }
        if (parameter.min !== undefined && numeric < parameter.min) {
          return false;
        }
        if (parameter.max !== undefined && numeric > parameter.max) {
          return false;
        }
      }
      if (parameter.type === "select" && parameter.options?.length) {
        const allowed = new Set(parameter.options.map((option) => option.value));
        if (!allowed.has(String(value))) {
          return false;
        }
      }
      if (parameter.type === "boolean" && value !== undefined && typeof value !== "boolean") {
        return false;
      }
    }

    if (payload.strategy === "rsi") {
      const oversold = Number(payload.parameters.oversold);
      const overbought = Number(payload.parameters.overbought);
      if (!Number.isFinite(oversold) || !Number.isFinite(overbought) || oversold >= overbought) {
        return false;
      }
    }

    if (payload.strategy === "ma_crossover") {
      const fast = Number(payload.parameters.fast_period);
      const slow = Number(payload.parameters.slow_period);
      if (!Number.isFinite(fast) || !Number.isFinite(slow) || fast >= slow) {
        return false;
      }
    }

    if (payload.strategy === "didi_needle") {
      const shortPeriod = Number(payload.parameters.short_period);
      const basePeriod = Number(payload.parameters.base_period);
      const longPeriod = Number(payload.parameters.long_period);
      if (
        !Number.isFinite(shortPeriod) ||
        !Number.isFinite(basePeriod) ||
        !Number.isFinite(longPeriod) ||
        !(shortPeriod < basePeriod && basePeriod < longPeriod)
      ) {
        return false;
      }
    }

    if (payload.strategy === "macd") {
      const fast = Number(payload.parameters.fast_period);
      const slow = Number(payload.parameters.slow_period);
      if (!Number.isFinite(fast) || !Number.isFinite(slow) || fast >= slow) {
        return false;
      }
    }

    return true;
  }, [currentDefinition.parameters, payload]);

  return (
    <div className="grid gap-6 xl:grid-cols-[420px_1fr]">
      <Card className="panel-hover">
        <CardHeader>
          <CardTitle>{editingTemplateId ? "Edit Strategy Template" : "Strategy Builder"}</CardTitle>
          <CardDescription>Create reusable strategy presets and apply them in Dashboard.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="template-name">Template Name</Label>
            <Input
              id="template-name"
              value={payload.name}
              onChange={(event) => setPayload((current) => ({ ...current, name: event.target.value }))}
              placeholder="My trend strategy"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="template-description">Description</Label>
            <Input
              id="template-description"
              value={payload.description ?? ""}
              onChange={(event) => setPayload((current) => ({ ...current, description: event.target.value }))}
              placeholder="Notes about this setup"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="template-strategy">Strategy</Label>
            <Select
              id="template-strategy"
              value={payload.strategy}
              onChange={(event) => {
                const nextStrategy = event.target.value as StrategyType;
                setEditingTemplateId(null);
                setPayload((current) => {
                  const nextPayload = buildDefaultPayload(nextStrategy, definitions);
                  return {
                    ...nextPayload,
                    name: current.name,
                    description: current.description,
                  };
                });
              }}
            >
              {definitions.map((definition) => (
                <option key={definition.key} value={definition.key}>
                  {definition.label}
                </option>
              ))}
            </Select>
            <p className="text-xs text-muted-foreground">{currentDefinition.description}</p>
          </div>

          <div className="space-y-3">
            {currentDefinition.parameters.map((parameter) => {
              const value = payload.parameters[parameter.key];

              if (parameter.type === "boolean") {
                return (
                  <div
                    key={parameter.key}
                    className="flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2"
                  >
                    <div>
                      <p className="text-sm font-medium">{parameter.label}</p>
                      <p className="text-xs text-muted-foreground">{parameter.key}</p>
                    </div>
                    <Switch
                      checked={Boolean(value)}
                      onCheckedChange={(checked) =>
                        setPayload((current) => ({
                          ...current,
                          parameters: {
                            ...current.parameters,
                            [parameter.key]: checked,
                          },
                        }))
                      }
                      aria-label={`Toggle ${parameter.label}`}
                    />
                  </div>
                );
              }

              if (parameter.type === "select") {
                return (
                  <div key={parameter.key} className="space-y-1.5">
                    <Label htmlFor={`param-${parameter.key}`}>{parameter.label}</Label>
                    <Select
                      id={`param-${parameter.key}`}
                      value={String(value ?? parameter.default)}
                      onChange={(event) =>
                        setPayload((current) => ({
                          ...current,
                          parameters: {
                            ...current.parameters,
                            [parameter.key]: event.target.value,
                          },
                        }))
                      }
                    >
                      {(parameter.options ?? []).map((option) => (
                        <option key={option.value} value={option.value}>
                          {option.label}
                        </option>
                      ))}
                    </Select>
                  </div>
                );
              }

              return (
                <div key={parameter.key} className="space-y-1.5">
                  <Label htmlFor={`param-${parameter.key}`}>{parameter.label}</Label>
                  <Input
                    id={`param-${parameter.key}`}
                    type="number"
                    min={parameter.min}
                    max={parameter.max}
                    step={parameter.step}
                    value={String(value ?? parameter.default)}
                    onChange={(event) =>
                      setPayload((current) => ({
                        ...current,
                        parameters: {
                          ...current.parameters,
                          [parameter.key]: parseNumericInput(
                            event.target.value,
                            parameter.type === "int" ? "int" : "float",
                          ),
                        },
                      }))
                    }
                  />
                </div>
              );
            })}
          </div>

          <div className="flex gap-2">
            <Button
              className="flex-1"
              disabled={!canSave || saveMutation.isPending}
              onClick={() => saveMutation.mutate(payload)}
            >
              <Save className="h-4 w-4" />
              {saveMutation.isPending ? "Saving..." : editingTemplateId ? "Update Template" : "Save Template"}
            </Button>
            {editingTemplateId ? (
              <Button
                variant="outline"
                onClick={() => {
                  setEditingTemplateId(null);
                  setPayload(buildDefaultPayload(payload.strategy, definitions));
                }}
              >
                Cancel
              </Button>
            ) : null}
          </div>

          {saveMutation.isError ? <Alert>{getApiErrorMessage(saveMutation.error)}</Alert> : null}
          {catalogQuery.isError ? <Alert>{getApiErrorMessage(catalogQuery.error)}</Alert> : null}
        </CardContent>
      </Card>

      <Card className="panel-hover">
        <CardHeader>
          <CardTitle>Saved Templates</CardTitle>
          <CardDescription>Select one template to apply in dashboard or edit existing setups.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {templatesQuery.isLoading ? (
            <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
              Loading templates...
            </div>
          ) : templatesQuery.isError ? (
            <Alert>{getApiErrorMessage(templatesQuery.error)}</Alert>
          ) : templatesQuery.data?.length ? (
            templatesQuery.data.map((template) => {
              const definition = definitions.find((item) => item.key === template.strategy);
              return (
                <div
                  key={template.id}
                  className="rounded-lg border border-border/80 bg-card/70 p-4"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h4 className="font-semibold">{template.name}</h4>
                      <p className="text-sm text-muted-foreground">
                        {template.description?.trim() || "No description"}
                      </p>
                      <p className="mt-2 text-xs text-muted-foreground">
                        {definition?.label ?? template.strategy.toUpperCase()} •{" "}
                        {summarizeParameters(template.parameters)}
                      </p>
                    </div>
                    <div className="flex gap-2">
                      <Button size="sm" onClick={() => onUseTemplate(template)}>
                        Use in Dashboard
                      </Button>
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => {
                          setEditingTemplateId(template.id);
                          setPayload({
                            name: template.name,
                            description: template.description ?? "",
                            strategy: template.strategy,
                            parameters: { ...template.parameters },
                          });
                        }}
                      >
                        Edit
                      </Button>
                      <Button
                        size="icon"
                        variant="ghost"
                        className="text-destructive hover:text-destructive"
                        disabled={deleteMutation.isPending}
                        onClick={() => deleteMutation.mutate(template.id)}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="rounded-md border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
              No strategy template yet. Create one using the builder.
            </div>
          )}

          {deleteMutation.isError ? <Alert>{getApiErrorMessage(deleteMutation.error)}</Alert> : null}
        </CardContent>
      </Card>
    </div>
  );
}
