import { useEffect, useState } from "react";
import { RotateCcw, Save } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { MultiSelect } from "@/components/ui/multi-select";
import { Switch } from "@/components/ui/switch";
import { formatCurrency } from "@/lib/format";
import type { AppSettings } from "@/types/settings";

interface SettingsPageProps {
  settings: AppSettings;
  onSave: (settings: AppSettings) => void;
  onReset: () => void;
}

export function SettingsPage({ settings, onSave, onReset }: SettingsPageProps) {
  const [draft, setDraft] = useState<AppSettings>(settings);

  const benchmarkOptions = [
    { label: "CDI (Brasil)", value: "CDI" },
    { label: "Ibovespa (^BVSP)", value: "^BVSP" },
    { label: "S&P 500 (^GSPC)", value: "^GSPC" },
  ];

  useEffect(() => {
    setDraft(settings);
  }, [settings]);

  return (
    <div className="space-y-6">
      <Card className="panel-hover">
        <CardHeader>
          <CardTitle>Default Backtest Configuration</CardTitle>
          <CardDescription>Applied every time the dashboard form is initialized.</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <div className="space-y-1.5">
            <Label htmlFor="settings-symbol">Default Symbol</Label>
            <Input
              id="settings-symbol"
              value={draft.defaults.symbol}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, symbol: event.target.value.toUpperCase() },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-benchmark">Default Benchmarks</Label>
            <MultiSelect
              id="settings-benchmark"
              options={benchmarkOptions}
              value={draft.defaults.benchmarkSymbols}
              onChange={(selected) => {
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, benchmarkSymbols: selected },
                }));
              }}
              placeholder="Select benchmarks"
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-lookback">Lookback Years</Label>
            <Input
              id="settings-lookback"
              type="number"
              min={1}
              max={20}
              value={draft.defaults.lookbackYears}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, lookbackYears: Number(event.target.value) || 1 },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-capital">Initial Capital</Label>
            <Input
              id="settings-capital"
              type="number"
              min={1000}
              className="[appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
              value={draft.defaults.initialCapital}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: {
                    ...current.defaults,
                    initialCapital: event.target.value === "" ? 0 : Number(event.target.value),
                  },
                }))
              }
            />
            <p className="text-xs text-muted-foreground">{formatCurrency(draft.defaults.initialCapital)}</p>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-commission">Commission</Label>
            <Input
              id="settings-commission"
              type="number"
              step={0.0001}
              min={0}
              value={draft.defaults.commission}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, commission: Number(event.target.value) || 0 },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-slippage">Slippage</Label>
            <Input
              id="settings-slippage"
              type="number"
              step={0.0001}
              min={0}
              value={draft.defaults.slippage}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, slippage: Number(event.target.value) || 0 },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-period">RSI Period</Label>
            <Input
              id="settings-period"
              type="number"
              min={2}
              max={200}
              value={draft.defaults.period}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, period: Number(event.target.value) || 14 },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-oversold">RSI Oversold</Label>
            <Input
              id="settings-oversold"
              type="number"
              min={1}
              max={99}
              value={draft.defaults.oversold}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, oversold: Number(event.target.value) || 30 },
                }))
              }
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="settings-overbought">RSI Overbought</Label>
            <Input
              id="settings-overbought"
              type="number"
              min={1}
              max={99}
              value={draft.defaults.overbought}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, overbought: Number(event.target.value) || 70 },
                }))
              }
            />
          </div>
          <div className="col-span-full flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2">
            <div>
              <p className="text-sm font-medium">Long-only as default</p>
              <p className="text-xs text-muted-foreground">Use only long positions unless disabled in the form.</p>
            </div>
            <Switch
              checked={draft.defaults.longOnly}
              onCheckedChange={(checked) =>
                setDraft((current) => ({
                  ...current,
                  defaults: { ...current.defaults, longOnly: checked },
                }))
              }
              aria-label="Toggle long-only default"
            />
          </div>
        </CardContent>
      </Card>

      <Card className="panel-hover">
        <CardHeader>
          <CardTitle>History Preferences</CardTitle>
          <CardDescription>Controls list behavior and navigation after new executions.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label htmlFor="settings-page-size">History Page Size</Label>
            <Input
              id="settings-page-size"
              type="number"
              min={10}
              max={500}
              step={5}
              value={draft.history.pageSize}
              onChange={(event) =>
                setDraft((current) => ({
                  ...current,
                  history: { ...current.history, pageSize: Number(event.target.value) || 25 },
                }))
              }
            />
          </div>

          <div className="flex items-center justify-between rounded-md border border-border/80 bg-muted/30 px-3 py-2">
            <div>
              <p className="text-sm font-medium">Auto-open History after backtest</p>
              <p className="text-xs text-muted-foreground">Jump to history details when a run finishes.</p>
            </div>
            <Switch
              checked={draft.history.autoOpenHistoryAfterBacktest}
              onCheckedChange={(checked) =>
                setDraft((current) => ({
                  ...current,
                  history: { ...current.history, autoOpenHistoryAfterBacktest: checked },
                }))
              }
              aria-label="Toggle auto open history"
            />
          </div>
        </CardContent>
      </Card>

      <div className="flex flex-wrap gap-3">
        <Button onClick={() => onSave(draft)}>
          <Save className="h-4 w-4" />
          Save Settings
        </Button>
        <Button variant="outline" onClick={onReset}>
          <RotateCcw className="h-4 w-4" />
          Reset Defaults
        </Button>
      </div>
    </div>
  );
}
