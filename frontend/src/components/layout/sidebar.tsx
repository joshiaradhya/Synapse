"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { LogOut, X } from "lucide-react";
import { PRIMARY_NAV_ITEMS, SECONDARY_NAV_ITEMS } from "@/lib/navigation";
import { cn } from "@/lib/utils";
import type { NavItem } from "@/types/navigation";
import { NavIcon } from "@/components/layout/nav-icon";
import { useAuth } from "@/features/auth/auth-context";

interface SidebarProps {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function SidebarLink({
  item,
  active,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      aria-current={active ? "page" : undefined}
      title={collapsed ? item.label : undefined}
      className={cn(
        "group flex items-center gap-2.5 rounded-sm px-2.5 py-2 text-[13px] font-medium transition-colors duration-100 ease-out",
        collapsed && "justify-center px-0",
        active
          ? "bg-surface-high text-on-surface"
          : "text-on-surface-variant hover:bg-surface-container hover:text-on-surface"
      )}
    >
      <NavIcon
        name={item.icon}
        className={cn(
          "h-4 w-4 shrink-0 transition-colors duration-100",
          active ? "text-primary" : "text-on-surface-variant group-hover:text-on-surface"
        )}
      />
      {collapsed ? <span className="sr-only">{item.label}</span> : <span className="truncate">{item.label}</span>}
    </Link>
  );
}

function SidebarBrand({ collapsed }: { collapsed: boolean }) {
  return (
    <Link
      href="/home"
      className={cn(
        "flex h-14 items-center gap-2.5 border-b border-outline-variant px-4",
        collapsed && "justify-center px-0"
      )}
    >
      <span
        aria-hidden="true"
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-sm bg-primary-container text-on-primary-container"
      >
        <svg viewBox="0 0 24 24" className="h-4 w-4 fill-none stroke-current" strokeWidth={2}>
          <circle cx="6" cy="12" r="2.2" />
          <circle cx="18" cy="6" r="2.2" />
          <circle cx="18" cy="18" r="2.2" />
          <path d="M8.1 11.1 15.9 6.9M8.1 12.9l7.8 4.2" strokeLinecap="round" />
        </svg>
      </span>
      {!collapsed ? (
        <span className="flex flex-col leading-none">
          <span className="font-display text-[20px] tracking-[-0.015em] text-on-surface">Synapse</span>
          <span className="font-mono text-[10px] tracking-[0.04em] text-on-surface-variant uppercase">
            Personal OS
          </span>
        </span>
      ) : (
        <span className="sr-only">Synapse</span>
      )}
    </Link>
  );
}

function SidebarNav({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();

  const isActive = (href: string) => pathname === href || pathname.startsWith(`${href}/`);

  return (
    <nav aria-label="Primary navigation" className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-4">
      <div className="flex flex-col gap-0.5">
        {!collapsed ? (
          <p className="mb-1.5 px-2.5 font-mono text-[11px] font-medium tracking-[0.04em] text-on-surface-variant/75 uppercase">
            Workspace
          </p>
        ) : null}
        {PRIMARY_NAV_ITEMS.map((item) => (
          <SidebarLink
            key={item.href}
            item={item}
            active={isActive(item.href)}
            collapsed={collapsed}
            onNavigate={onNavigate}
          />
        ))}
      </div>

      <div className="flex flex-col gap-0.5 border-t border-outline-variant pt-4">
        {!collapsed ? (
          <p className="mb-1.5 px-2.5 font-mono text-[11px] font-medium tracking-[0.04em] text-on-surface-variant/75 uppercase">
            Modules
          </p>
        ) : null}
        {SECONDARY_NAV_ITEMS.map((item) => (
          <SidebarLink
            key={item.href}
            item={item}
            active={isActive(item.href)}
            collapsed={collapsed}
            onNavigate={onNavigate}
          />
        ))}
      </div>
    </nav>
  );
}

function SidebarFooter({ collapsed }: { collapsed: boolean }) {
  const { user, logout } = useAuth();

  return (
    <div
      className={cn(
        "border-t border-outline-variant px-3 py-3 text-[12px] text-on-surface-variant",
        collapsed && "flex flex-col items-center gap-2 px-0"
      )}
    >
      {collapsed ? (
        <button
          type="button"
          onClick={() => void logout()}
          title={user ? `Sign out (${user.email})` : "Sign out"}
          aria-label="Sign out"
          className="flex h-8 w-8 items-center justify-center rounded-sm text-on-surface-variant transition-colors hover:bg-surface-high hover:text-on-surface"
        >
          <LogOut className="h-4 w-4" aria-hidden="true" />
        </button>
      ) : (
        <div className="flex items-center justify-between gap-2 rounded-sm border border-outline-variant bg-surface-low px-2.5 py-2">
          <div className="min-w-0">
            <p className="truncate text-[12px] font-medium text-on-surface">
              {user?.email ?? "Signed in"}
            </p>
            <p className="font-mono text-[10px] text-on-surface-variant">HttpOnly session</p>
          </div>
          <button
            type="button"
            onClick={() => void logout()}
            title="Sign out"
            aria-label="Sign out"
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-sm text-on-surface-variant transition-colors hover:bg-surface-high hover:text-on-surface"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      )}
    </div>
  );
}

export function Sidebar({ collapsed, mobileOpen, onCloseMobile }: SidebarProps) {
  return (
    <>
      {/* Desktop persistent sidebar */}
      <aside
        className={cn(
          "hidden h-full shrink-0 flex-col border-r border-outline-variant bg-surface-lowest transition-[width] duration-200 ease-[cubic-bezier(0.2,0,0,1)] md:flex",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <SidebarBrand collapsed={collapsed} />
        <SidebarNav collapsed={collapsed} />
        <SidebarFooter collapsed={collapsed} />
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 flex md:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <button
            type="button"
            aria-label="Close navigation menu"
            onClick={onCloseMobile}
            className="fixed inset-0 bg-black/60"
          />
          <aside className="relative z-10 flex h-full w-64 max-w-[85vw] flex-col border-r border-outline-variant bg-surface-lowest">
            <div className="flex items-center justify-between border-b border-outline-variant pr-2">
              <div className="flex-1">
                <SidebarBrand collapsed={false} />
              </div>
              <button
                type="button"
                onClick={onCloseMobile}
                aria-label="Close navigation"
                className="flex h-8 w-8 items-center justify-center rounded-sm text-on-surface-variant hover:bg-surface-high hover:text-on-surface"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <SidebarNav collapsed={false} onNavigate={onCloseMobile} />
            <SidebarFooter collapsed={false} />
          </aside>
        </div>
      ) : null}
    </>
  );
}
