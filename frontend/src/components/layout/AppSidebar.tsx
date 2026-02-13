import { BarChart3, Blocks, FlaskConical, History, LayoutDashboard, Settings, Trophy } from "lucide-react";

import { cn } from "@/lib/utils";
import type { AppPage } from "@/types/navigation";

const navItems = [
  { key: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { key: "signal_blocks", label: "Signal Blocks", icon: Blocks },
  { key: "optimization", label: "Optimization", icon: FlaskConical },
  { key: "strategies", label: "Strategies", icon: BarChart3 },
  { key: "history", label: "History", icon: History },
  { key: "ranking", label: "Ranking", icon: Trophy },
  { key: "settings", label: "Settings", icon: Settings },
] as const;

interface AppSidebarProps {
  currentPage: AppPage;
  onNavigate: (page: AppPage) => void;
}

export function AppSidebar({ currentPage, onNavigate }: AppSidebarProps) {
  return (
    <aside className="hidden w-64 flex-col border-r border-border/80 bg-card/70 px-3 py-4 backdrop-blur-xl lg:flex">
      <div className="mb-8 px-3">
        <p className="text-xs uppercase tracking-[0.25em] text-muted-foreground">Research Desk</p>
        <h1 className="mt-2 text-lg font-semibold">Quant Research Agent</h1>
      </div>
      <nav className="space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          const isActive = item.key === currentPage;
          return (
            <button
              key={item.key}
              className={cn(
                "flex w-full items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                isActive ? "bg-primary/20 text-primary" : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
              )}
              type="button"
              onClick={() => onNavigate(item.key)}
            >
              <Icon className="h-4 w-4" />
              {item.label}
            </button>
          );
        })}
      </nav>
    </aside>
  );
}
