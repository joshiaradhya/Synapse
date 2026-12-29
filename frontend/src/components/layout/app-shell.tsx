"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Sidebar } from "@/components/layout/sidebar";
import { Topbar } from "@/components/layout/topbar";
import { useTheme } from "@/components/ui/theme-provider";
import { getSettings } from "@/services/workspace-ext";
import type { UserSettings } from "@/types/api";

export function applyUserAppearance(settings: Pick<UserSettings, "density" | "accent_color" | "font_scale" | "reduced_motion" | "high_contrast">) {
  const root = document.documentElement;
  root.dataset.density = settings.density;
  root.dataset.accent = settings.accent_color;
  root.dataset.fontScale = String(settings.font_scale / 100);
  root.dataset.reducedMotion = String(settings.reduced_motion);
  root.dataset.highContrast = String(settings.high_contrast);
  root.style.setProperty("--synapse-font-scale", String(settings.font_scale / 100));
}

export function AppShell({ children }: { children: ReactNode }) {
  const { setTheme } = useTheme();
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getSettings().then((settings) => {
      if (cancelled) return;
      setTheme(settings.appearance);
      applyUserAppearance(settings);
    }).catch(() => {
      // Application defaults remain usable if preference loading is unavailable.
    });
    return () => { cancelled = true; };
  }, [setTheme]);

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-surface text-on-surface">
      <Sidebar
        collapsed={sidebarCollapsed}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <Topbar
          sidebarCollapsed={sidebarCollapsed}
          onToggleSidebar={() => setSidebarCollapsed((prev) => !prev)}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="min-w-0 flex-1 overflow-y-auto px-[clamp(1rem,2.5vw,2rem)] py-[clamp(1rem,2vw,1.75rem)]">
          <div className="synapse-enter mx-auto w-full max-w-[1360px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
