import { useEffect, useMemo, useState } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { DashboardPage } from "@/pages/DashboardPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { OptimizationPage } from "@/pages/OptimizationPage";
import { RankingPage } from "@/pages/RankingPage";
import { SettingsPage } from "@/pages/SettingsPage";
import { SignalBlocksPage } from "@/pages/SignalBlocksPage";
import { StrategiesPage } from "@/pages/StrategiesPage";
import type { AppPage } from "@/types/navigation";
import { DEFAULT_APP_SETTINGS, type AppSettings } from "@/types/settings";
import type { StrategyTemplate } from "@/types/strategy";

const SETTINGS_STORAGE_KEY = "quant-app-settings";

function loadSettings(): AppSettings {
  const raw = localStorage.getItem(SETTINGS_STORAGE_KEY);
  if (!raw) {
    return DEFAULT_APP_SETTINGS;
  }
  try {
    const parsed = JSON.parse(raw);
    const legacyBenchmark = parsed?.defaults?.benchmarkSymbol;
    const benchmarkSymbols = Array.isArray(parsed?.defaults?.benchmarkSymbols)
      ? parsed.defaults.benchmarkSymbols
      : legacyBenchmark
        ? [legacyBenchmark]
        : DEFAULT_APP_SETTINGS.defaults.benchmarkSymbols;
    return {
      defaults: {
        ...DEFAULT_APP_SETTINGS.defaults,
        ...parsed?.defaults,
        benchmarkSymbols,
      },
      history: {
        ...DEFAULT_APP_SETTINGS.history,
        ...parsed?.history,
      },
    };
  } catch {
    return DEFAULT_APP_SETTINGS;
  }
}

export function App() {
  const [currentPage, setCurrentPage] = useState<AppPage>("dashboard");
  const [settings, setSettings] = useState<AppSettings>(loadSettings);
  const [selectedTemplate, setSelectedTemplate] = useState<StrategyTemplate | null>(null);
  const [historyBacktestId, setHistoryBacktestId] = useState<number | null>(null);

  useEffect(() => {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
  }, [settings]);

  const dashboardDefaults = useMemo(
    () => ({
      symbol: settings.defaults.symbol,
      benchmarkSymbols: settings.defaults.benchmarkSymbols,
      lookbackYears: settings.defaults.lookbackYears,
      period: settings.defaults.period,
      oversold: settings.defaults.oversold,
      overbought: settings.defaults.overbought,
      longOnly: settings.defaults.longOnly,
      initialCapital: settings.defaults.initialCapital,
      commission: settings.defaults.commission,
      slippage: settings.defaults.slippage,
    }),
    [settings],
  );

  return (
    <AppShell currentPage={currentPage} onNavigate={setCurrentPage}>
      {currentPage === "dashboard" ? (
        <DashboardPage
          defaults={dashboardDefaults}
          selectedTemplate={selectedTemplate}
          onBacktestCompleted={() => {
            if (settings.history.autoOpenHistoryAfterBacktest) {
              setCurrentPage("history");
            }
          }}
        />
      ) : null}

      {currentPage === "optimization" ? (
        <OptimizationPage
          defaults={dashboardDefaults}
          selectedTemplate={selectedTemplate}
          onOpenHistory={() => setCurrentPage("history")}
        />
      ) : null}

      {currentPage === "signal_blocks" ? <SignalBlocksPage defaults={dashboardDefaults} /> : null}

      {currentPage === "strategies" ? (
        <StrategiesPage
          onUseTemplate={(template) => {
            setSelectedTemplate(template);
            setCurrentPage("dashboard");
          }}
        />
      ) : null}

      {currentPage === "history" ? (
        <HistoryPage pageSize={settings.history.pageSize} initialBacktestId={historyBacktestId} />
      ) : null}

      {currentPage === "ranking" ? (
        <RankingPage
          onOpenHistoryBacktest={(backtestId) => {
            setHistoryBacktestId(backtestId);
            setCurrentPage("history");
          }}
        />
      ) : null}

      {currentPage === "settings" ? (
        <SettingsPage
          settings={settings}
          onSave={(nextSettings) => setSettings(nextSettings)}
          onReset={() => setSettings(DEFAULT_APP_SETTINGS)}
        />
      ) : null}
    </AppShell>
  );
}
