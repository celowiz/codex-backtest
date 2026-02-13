import type { PropsWithChildren } from "react";

import { AppHeader } from "@/components/layout/AppHeader";
import { AppSidebar } from "@/components/layout/AppSidebar";
import type { AppPage } from "@/types/navigation";

interface AppShellProps extends PropsWithChildren {
  currentPage: AppPage;
  onNavigate: (page: AppPage) => void;
}

export function AppShell({ children, currentPage, onNavigate }: AppShellProps) {
  return (
    <div className="min-h-screen lg:flex">
      <AppSidebar currentPage={currentPage} onNavigate={onNavigate} />
      <div className="flex min-h-screen flex-1 flex-col">
        <AppHeader currentPage={currentPage} onNavigate={onNavigate} />
        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}
