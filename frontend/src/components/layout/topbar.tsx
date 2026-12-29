"use client";

import { usePathname } from "next/navigation";
import Link from "next/link";
import { Menu, PanelLeft, Search } from "lucide-react";
import { getNavItemByHref } from "@/lib/navigation";
import { Button } from "@/components/ui/button";
import { ThemeToggle } from "@/components/ui/theme-toggle";
import { NotificationBell } from "@/features/notifications/notification-bell";
import { useAuth } from "@/features/auth/auth-context";

interface TopbarProps {
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  onOpenMobileMenu: () => void;
}

export function Topbar({ sidebarCollapsed, onToggleSidebar, onOpenMobileMenu }: TopbarProps) {
  const pathname = usePathname();
  const activeItem = getNavItemByHref(pathname);
  const title = pathname === "/profile" ? "Profile" : activeItem?.label ?? "Synapse";
  const { user } = useAuth();

  return (
    <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-outline-variant bg-surface px-4 md:px-6">
      <div className="flex min-w-0 items-center gap-2">
        <Button
          variant="ghost"
          size="icon"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="md:hidden"
        >
          <Menu className="h-4 w-4" />
        </Button>

        <Button
          variant="ghost"
          size="icon"
          onClick={onToggleSidebar}
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden md:inline-flex"
        >
          <PanelLeft className="h-4 w-4" />
        </Button>

        <span className="h-4 w-px bg-outline-variant" aria-hidden="true" />

        <h1 className="truncate font-display text-[22px] leading-none tracking-[-0.015em] text-on-surface">
          {title}
        </h1>
      </div>

      <div className="flex items-center gap-2">
        <NotificationBell />
        <Link href="/profile" aria-label={`Open profile for ${user?.email ?? "your account"}`} title="Profile" className="flex h-8 w-8 items-center justify-center rounded-full border border-outline-variant bg-surface-container text-[12px] font-semibold text-on-surface hover:bg-surface-high focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
          {(user?.email?.[0] ?? "U").toUpperCase()}
        </Link>
        <button
          type="button"
          disabled
          title="Command palette will be wired in a future phase"
          aria-label="Search (available in a future phase)"
          className="hidden h-8 items-center gap-2 rounded-sm border border-outline-variant bg-surface-low px-2.5 text-[12px] text-on-surface-variant opacity-75 sm:inline-flex"
        >
          <Search className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Search…</span>
          <kbd className="rounded-sm border border-outline-variant bg-surface-container px-1.5 py-0.5 font-mono text-[10px] leading-none text-on-surface-variant">
            ⌘K
          </kbd>
        </button>

        <ThemeToggle />
      </div>
    </header>
  );
}
