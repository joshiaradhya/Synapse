"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { listNotifications } from "@/services/workspace-ext";

export function NotificationBell() {
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    let cancelled = false;
    let inFlight = false;
    const refresh = async () => {
      if (cancelled || inFlight || document.visibilityState === "hidden") return;
      inFlight = true;
      try {
        const data = await listNotifications(0, 1);
        if (!cancelled) setUnread(data.unread_count);
      } catch {
        // Keep the last known badge when the inbox is temporarily unavailable.
      } finally {
        inFlight = false;
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 60_000);
    const onVisibility = () => { if (document.visibilityState === "visible") void refresh(); };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("synapse:notifications-updated", refresh);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("synapse:notifications-updated", refresh);
    };
  }, [pathname]);

  return (
    <Link href="/notifications" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"}
      className="relative inline-flex h-8 w-8 items-center justify-center rounded-sm text-on-surface-variant transition-colors hover:bg-surface-high hover:text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary">
      <Bell className="h-4 w-4" aria-hidden="true" />
      {unread > 0 ? <span aria-hidden="true" className="absolute -right-1 -top-1 min-w-4 rounded-full bg-primary-container px-1 text-center font-mono text-[10px] leading-4 text-on-primary-container">{unread > 99 ? "99+" : unread}</span> : null}
    </Link>
  );
}
