import { MoonStar, SunMedium } from "lucide-react";

import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/select";
import { useTheme } from "@/hooks/use-theme";
import type { AppPage } from "@/types/navigation";

const pageMeta: Record<AppPage, { title: string; subtitle: string }> = {
  dashboard: {
    title: "Dashboard",
    subtitle: "Institutional Research",
  },
  signal_blocks: {
    title: "Signal Blocks",
    subtitle: "Visual Rule Builder",
  },
  optimization: {
    title: "Optimization",
    subtitle: "Optuna Studies",
  },
  strategies: {
    title: "Strategies",
    subtitle: "Strategy Builder",
  },
  history: {
    title: "History",
    subtitle: "Executed Backtests",
  },
  ranking: {
    title: "Ranking",
    subtitle: "Strategy Leaderboard",
  },
  settings: {
    title: "Settings",
    subtitle: "Workspace Preferences",
  },
};

interface AppHeaderProps {
  currentPage: AppPage;
  onNavigate: (page: AppPage) => void;
}

export function AppHeader({ currentPage, onNavigate }: AppHeaderProps) {
  const { theme, toggleTheme } = useTheme();
  const meta = pageMeta[currentPage];

  return (
    <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-border/80 bg-background/70 px-4 backdrop-blur-xl lg:px-8">
      <div>
        <p className="text-xs uppercase tracking-[0.25em] text-muted-foreground">{meta.subtitle}</p>
        <h2 className="text-lg font-semibold">{meta.title}</h2>
      </div>
      <div className="flex items-center gap-3">
        <Select
          className="w-36 lg:hidden"
          value={currentPage}
          onChange={(event) => onNavigate(event.target.value as AppPage)}
          aria-label="Navigate pages"
        >
          <option value="dashboard">Dashboard</option>
          <option value="signal_blocks">Signal Blocks</option>
          <option value="optimization">Optimization</option>
          <option value="strategies">Strategies</option>
          <option value="history">History</option>
          <option value="ranking">Ranking</option>
          <option value="settings">Settings</option>
        </Select>
        <Button size="icon" variant="outline" onClick={toggleTheme} aria-label="Toggle theme">
          {theme === "dark" ? <SunMedium className="h-4 w-4" /> : <MoonStar className="h-4 w-4" />}
        </Button>
        <Avatar initials="QRA" />
      </div>
    </header>
  );
}
